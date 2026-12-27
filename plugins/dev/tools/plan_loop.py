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

There is no review loop. A `go` verdict completes the plan. Anything else —
blocking findings or questions only the operator can rule — exits 4 with a
document: the role's hand-back (plan_questions_rN.json, plan_review_rN.json)
rendered through asks.py into the slice's asks/, one ask per question or
finding, for the session to register with Pilot (docs/pilot.md). The
answers go into plan.md's rulings section; the rerun resumes the paused
pass, and after a review it always dispatches ONE writer fix pass, which
resolves every finding the rulings do not overrule. No review follows it.
A review finding that is a gap (`is_gap`: blocking, no options to choose
between) needs no product choice and never reaches the operator: it goes to
that same fix pass, and a review of gaps alone goes on to it with no exit.

  exit 0 — plan complete: a reviewer verdict is on file and the plan parses
           as run_loop.py's phase queue.
  exit 4 — operator input needed: the writer's questions, or the review's
           findings, as the document named on stdout and in plan_state.json's
           `exit`. Answer it, rerun — the loop continues where it paused.
  exit 3 — bailed (plan_bailout.json): an agent reported blocked, a
           protocol failure, or this environment lacks a tool, a service or
           a secret at GO.

The loop never resumes an agent session but to nudge it: every pass is a
fresh context reading its inputs from the slice folder (slice.md, plan.md,
the review). Rulings reach agents through plan.md only — dispatch prompts
carry pointers, not relayed content. State persists in
<slice>/plan_state.json across invocations, the last exit as its `exit`.

One loop plans a slice at a time: it holds <slice>/plan.lock for the run,
the lock's note naming its KubeCoder environment, host and pid with a
heartbeat (loop_locks.SliceLock), and plan_state.json's `driver` recording
the same for `status`. A second plan loop — or one started while the
slice's run loop holds run.lock — is refused with exit 2, naming the holder.

The loop is the first to run on a slice, so it creates and commits the
slice's close-out report (<slice>/close-out.json, the store — the
close-out.md and close-out-record.md rendered from it are docs/close-out.md's)
before its first dispatch. At exit 0 it seeds that report's actions from the plan: one entry
per `## Push holds` repo, listing the criteria verification.json marks
`owed_after` that push, and one per other act a criterion is owed after, in
the plan-writer's words (`owed_act`, `owed_how`, `owed_work`) — each entered
once, however often the loop reruns. It renders nothing: the
report is the run's to render, and registering it the run's continuation.

The loop pushes the spec repo after each commit of its own and after each
session it dispatched returns, where `push.enabled` is on and the launch
carries `--spec-push` (spec_repo_push.push_spec); a push it could not make, or was
not permitted to, is plan_state.json's `spec_unpushed` until one lands.

All loop and session output goes to <slice>/plan_log.txt; stdout carries the
log-file line plus one terse timestamped line per pass start and the final
verdict; -v/--verbose echoes the full log there too.

`run --detach` takes the loop out of the launching shell, as the run loop's
does, and `wait` is what the stage's session waits on inside its turn: a
foreground call under the Bash tool's cap that answers with a
signal, never a report (docs/pilot.md § A turn's end is the run's end).
`wait` publishes the loop's steps to Pilot, and the launch its first list
before it hands back (`publish_launch`); `progress` is the stage session's
own publish of them before the loop exists — `--ground start` before the
plan-preparer's dispatch lists the grounding pending, then starts it, and
notes the preparer's start in plan_debrief.json (debrief.py's `ground`);
`--ground done` once it returned makes the preparer's entry there, then
sends the grounding done with the seconds from its start — so Pilot's tile
shows the planning's steps from its start. It touches no state file and no
lock: the grounding's start waits in the slice's run records
(`GROUND_CLOCK`).

Pilot's halt file (loop_halts.HALT_FILE) is looked for before every pass:
present, the loop exits 7 with plan_state.json current, and the rerun once
it is gone takes the next pass; present at the start, nothing runs. A pass
whose session the account's usage limit ended exits 7 too, the reset in the
exit's record, and the rerun runs it again under its round. `stop` interrupts
a running loop as Ctrl-C does.

A ruling another slice's planning sends this one, or an entry another
slice's close-out folds into it (close_out.py fold), once the preparer has
seeded plan.md — its requirements still open, or the loop running — is
<slice>/incoming_rulings.md, committed by its sender. Before every writer
pass, the first one included, and once more at the end, the loop moves its
text to the end of
plan.md's rulings section, deletes it and commits both by name; a fold at
the end takes one more writer pass, unreviewed, as the fix pass is.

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
import json
import os
import re
import subprocess
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

# The loop is kc-native and shares the run loop's seams rather than carrying
# twins: run_kc_session is the one kc dispatch helper, parse_plan the one
# plan-shape authority, and the target repo's root comes from `git rev-parse
# --show-toplevel` in the process cwd — not from `__file__`, which locates the
# plugin these tools ship in, never the repo being planned.
import asks  # noqa: E402
import asks_checks  # noqa: E402
import by_hand  # noqa: E402
import debrief  # noqa: E402
import github_target  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import loop_basics  # noqa: E402
import loop_errors  # noqa: E402
import loop_git  # noqa: E402
import loop_halts  # noqa: E402
import loop_locks  # noqa: E402
import pilot_progress  # noqa: E402
import pilot_steps  # noqa: E402
import project_config  # noqa: E402
import run_needs  # noqa: E402
import run_records  # noqa: E402
import spec_repo_push  # noqa: E402
from close_out import dispatch_line  # noqa: E402
from close_out_edits import SEEDED, seed_action  # noqa: E402
from close_out_store import ReportError, init_report, report_path, store_path  # noqa: E402
from detached_run import (  # noqa: E402
    WAIT_FOR_HELP,
    _exit_status,
    run_detached,
    stop_driver,
    wait_on_driver,
)
from gate_commands import ResolvedTarget  # noqa: E402
from kc_session import (  # noqa: E402
    SPAWN_ENV,
    _orchestrator_record,
    _transcript_path,
    spawn_flags,
)
from loop_basics import _now_hms, _read_json  # noqa: E402
from loop_errors import Halted  # noqa: E402
from loop_halts import EXIT_HALTED  # noqa: E402
from loop_locks import SliceLock, driver_line, holder_note  # noqa: E402
from plan_phases import (  # noqa: E402
    SECTION_HEADING_RE,
    is_repo_path,
    parse_plan,
    plan_size,
)
from plan_rulings import parse_push_holds, parse_rulings  # noqa: E402
from plugin_install import (  # noqa: E402
    assert_plugin_current,
    plugin_version,
    resolve_skills,
)
from role_verdicts import _protocol_failure_detail, assert_verification_keys  # noqa: E402
from run_prompts import PHILOSOPHY_LINE, skill_line, skills_named  # noqa: E402
from run_questions import render_asks_document  # noqa: E402
from run_records import RunRecords, run_records_dir  # noqa: E402
from spec_repo_push import SPEC_PUSH_HELP, spec_unpushed_line  # noqa: E402
from step_lists import PROGRESS_START, _append_wait_line  # noqa: E402

SCRIPT = Path(__file__).resolve()
PLAN_TEMPLATE_DOC = SCRIPT.parents[1] / "docs" / "plan-template.md"

TIMEOUTS = {"plan-writer": 7200, "plan-reviewer": 3600}
NUDGE_TIMEOUT = 900

# Model/effort per role, passed explicitly on every dispatch (sub-agents
# inherit from the dispatching session).
MODELS: dict[str, tuple[str, str | None]] = {
    "plan-writer": ("opus", "xhigh"),
    "plan-reviewer": ("opus", "xhigh"),
}

VERDICTS = {
    "plan-writer": {"done", "questions", "blocked"},
    "plan-reviewer": {"go", "issues", "questions"},
}

# The label of each of the planning's steps on Pilot's tile, by kind: the
# grounding, which the stage's session publishes before the loop exists
# (`progress`) and the loop seeds done, then the loop's own passes, a round
# from the second on with its number after it.
STEP_LABELS = {"ground": "Plan · ground", "write": "Plan · write",
               "review": "Plan · review"}

# Where the grounding's start waits between the session's `progress --ground
# start` (or `active`) and its `--ground done`, which times the step from it:
# a file of the slice's run records (run_records.run_records_dir), outside the
# spec repo, so the wait dirties no slice folder. The preparer's own start,
# for its entry in plan_debrief.json, is noted apart, in that file
# (debrief.py's `ground`), by the same two calls.
GROUND_CLOCK = "grounding.json"

# The why of the writer's pass after the operator answered its questions,
# the loop's own words; a pass after a review takes the review's findings'
# headlines, and one after a stop the stop's reason (`_why_next`).
QUESTIONS_WHY = "Follows the operator's answers to the writer's questions"

# The passes Pilot's halt stops the loop before, by the state's `phase`.
HALT_PASSES = {
    "writing": "plan-writer pass",
    "fixing": "plan-writer fix pass",
    "reviewing": "plan-reviewer pass",
}

# Files the loop itself writes into the slice folder. They are working state,
# not slice artifacts, so they are excluded from every cleanliness check: the
# loop must not read its own output as an agent leaving work uncommitted.
LOOP_OWNED_FILES = frozenset({
    "plan_log.txt",       # loop + session output, appended across runs
    "plan_state.json",    # loop-owned state; survives so a rerun can resume
    "plan_bailout.json",  # bail record, rewritten each run
    "plan.lock",          # the loop's lock; its note names the live holder
    debrief.PLAN_FILE,    # every pass's debrief, committed with the folder
})
# The report's rendered files. The loop renders neither — the run renders the
# report — and a copy left modified in the folder is no agent's work left
# uncommitted, so the cleanliness checks pass it by as they pass the files
# above. The store itself is an agent's commit and stays checked.
RENDERED_FILES = frozenset({"close-out.md", "close-out-record.md"})

# The width a criterion quoted in a push hold's action is shortened to.
SEED_CRITERION_WIDTH = 100

# How a criterion words the act it waits on (docs/plan-template.md
# § verification.json): the act, how to do it, and the work after it.
OWED_TEXTS = ("owed_act", "owed_how", "owed_work")

# A slice folder's name — its number, then its slug (`NNN_slug`).
SLICE_FOLDER_RE = re.compile(r"^\d{3,}_")

# The findings of a review that come to the operator, by the class the
# reviewer gives each in plan_review_rN.json; an advisory note stays in the
# prose review.
FINDING_CLASSES = ("blocking", "operator")

# What marks a plan line as citing a scratch clone (AIWF-162): those clones
# are this environment's, and the run may start in another. A plan cites
# another repository as `github:<owner>/<Repo>`. The citation is a clone's
# path: `/work/scratch/` or `../scratch/` and a clone's real name, with or
# without a path in the clone after it. The scratch root named alone, or a
# `<placeholder>` or an ellipsis where the name goes, cites no clone
# (AIWF-252), so a plan can quote a record line that names the directory.
SCRATCH_CITATION_RE = re.compile(r"(?:/work|\.\.)/scratch/[A-Za-z0-9_]", re.ASCII)

# A ruling another slice's planning sends this slice while its loop runs
# (AIWF-169): the sender commits it here by name, never into plan.md, which
# is this loop's writer's, and the loop folds it into plan.md's rulings
# section (`_fold_incoming`). What the fold reads: a Markdown heading, which
# the file may not hold; a code fence, which hides one; the rulings
# section's heading, as the digest's DIGEST_SECTIONS prefix reads it; and
# the slice a ruling's bullet names as its sender.
INCOMING_RULINGS = "incoming_rulings.md"
MD_HEADING_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
RULINGS_HEADING_RE = re.compile(r"^## +requirements\b", re.I)
RULING_FROM_RE = re.compile(r"\bfrom slice (\d{3,})\b", re.I)


# The secrets an environment's `.kubecoder/config.yaml` declares, held against
# the pod's at GO (AIWF-331). RecipeImportServer slice 003's planning pushed
# three `secrets:` entries, and nothing noticed that its own pod, started
# before them, had none: the plan-writer found out by running `env`. The two
# keys are KubeCoder's: `secrets:`, a mapping of a variable's name to a catalog
# key, and `secretFiles:`, a list of catalog keys, each a file of that name in
# SECRET_FILES_DIR. `kc env describe` lists neither, so the pod is asked
# itself, for the variable's name and the file's path alone: no value is read.
SECRET_ITEM_RE = re.compile(r"[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?\s*:(?:\s|$)")
SECRET_FILES_DIR = Path("/run/secrets")


def config_secrets(text: str) -> tuple[set[str], set[str]]:
    """The secrets an environment's `.kubecoder/config.yaml` declares: the
    variables its `secrets:` mapping names, and the catalog keys its
    `secretFiles:` list names. The line scan `kc_environment.config_services`
    makes: comments skipped, each key's lines ending at the next top-level
    key."""
    names: set[str] = set()
    files: set[str] = set()
    key = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            key = stripped.split("#")[0].strip()
        elif key == "secrets:":
            if match := SECRET_ITEM_RE.match(stripped):
                names.add(match.group(1))
        elif key == "secretFiles:":
            if match := kc_environment.SERVICE_ITEM_RE.match(stripped):
                files.add(match.group(1))
    return names, files


def secrets_check(rulings: list, host_root: Path, relaunch: str) -> str | None:
    """The missing-secrets message (a bail's `details`), None when the pod has
    every secret the host's environment config declares. The host's alone, as
    for services: its config is the pod's. It is held whatever the plan
    targets, since a secret reaches every command the pod runs and nothing
    says which of them needs it, unless the rulings waive the host whole
    (`run_needs.tools_waived`). A variable set to an empty value counts as set:
    a restart, the fix this names, would not change it."""
    host = Path(host_root).resolve()
    config = host / kc_environment.ENV_CONFIG_REL
    names, files = config_secrets(loop_basics._read_text(config))
    missing = [f"- {name} — declared under `secrets:`, not set in this pod"
               for name in sorted(names) if name not in os.environ]
    missing += [f"- {SECRET_FILES_DIR / key} — declared under `secretFiles:`, "
                "not in this pod"
                for key in sorted(files)
                if not (SECRET_FILES_DIR / key).exists()]
    if not missing or run_needs.tools_waived(host, rulings):
        return None
    return "\n".join([
        f"{config} declares secrets this pod does not have (it predates those "
        "lines; `kc env restart` applies them):", *missing,
        "The restart ends every session in the environment, so this is the "
        f"operator's; {relaunch}. To plan without them instead, waive the "
        "repo's gates in plan.md's `## Driver rulings` (`gate`, and `accept` "
        "for lint and build)."])


def is_gap(finding: dict) -> bool:
    """Whether a review finding is a gap: a `blocking` one that says its
    disposition as a `proposal`, with no `options` to choose between. A gap
    needs no product choice, so it goes to the writer's fix pass and never
    to the operator; an `operator` finding, or any with options, is the
    operator's to rule."""
    return finding.get("class") == "blocking" and not finding.get("options")


def _target_key(target: str) -> str:
    """A hold target or an `owed_after` as the seed compares them — the
    backticks and trailing slash a hand-written one may carry set aside."""
    return target.strip().strip("`").strip().rstrip("/")


def _owed_text(item: dict, key: str) -> str:
    """A text the plan-writer gave a criterion, its outer blanks off; empty
    where it gave none, or no text."""
    value = item.get(key)
    return value.strip() if isinstance(value, str) else ""


def owed_groups(items: list[dict]) -> dict[str, list[dict]]:
    """The criteria marked `owed_after`, by the act they wait on
    (`_target_key` of the `owed_after`, on one line), each in file order."""
    groups: dict[str, list[dict]] = {}
    for item in items:
        after = " ".join(_owed_text(item, "owed_after").split())
        if after:
            groups.setdefault(_target_key(after), []).append(item)
    return groups


def _ids(items: list[dict]) -> list[str]:
    return [str(item.get("id") or "?") for item in items]


def _owed_words(owed: list[dict], headline: str = "") -> list[str]:
    """What the criteria sharing an act say of it, a paragraph each and none
    twice: each one's `owed_act` but the action's `headline`, and its
    `owed_how`, whole."""
    texts = [text for item in owed
             for text in (_owed_text(item, "owed_act"), _owed_text(item, "owed_how"))]
    return [text for text in dict.fromkeys(texts)
            if text and " ".join(text.split()) != headline]


def _owed_proposal(owed: list[dict], stock: str, act: str = "") -> str:
    """The proposal of an owed act: `stock`, which asks for the operator's
    word that it has happened; or, where settling a criterion is work after
    the act, `act`, that work, and what their word settles of the rest."""
    works = list(dict.fromkeys(
        work for item in owed
        if (work := " ".join(_owed_text(item, "owed_work").split()))))
    if not works:
        return stock
    rest = _ids([item for item in owed if not _owed_text(item, "owed_work")])
    said = [work if work.endswith((".", "!", "?")) else f"{work}."
            for work in works]
    if rest:
        said.append("Your word that it has happened settles "
                    f"{', '.join(rest)}: the session writes it into "
                    "verification.json.")
    return " ".join([act, *said] if act else said)


def owed_faults(items: list[dict], held: set[str]) -> list[str]:
    """What keeps the criteria's own words from seeding the actions they are
    owed after, one line each; `held` are the push holds' targets, by
    `_target_key`. An act takes its `owed_act` and its `owed_how` from any
    of the criteria that share it, and a held push takes neither, since the
    loop words that act itself."""
    faults: list[str] = []
    for item in items:
        vid = item.get("id") or "?"
        for key in OWED_TEXTS:
            if key not in item:
                continue
            if not _owed_text(item, key):
                faults.append(f"{vid}: `{key}` holds no text")
            elif not _owed_text(item, "owed_after"):
                faults.append(f"{vid}: `{key}` without `owed_after`")
    for after, group in owed_groups(items).items():
        who = f"{', '.join(_ids(group))}, owed after `{after}`"
        acts = {_owed_text(item, "owed_act") for item in group} - {""}
        how = any(_owed_text(item, "owed_how") for item in group)
        if after in held:
            if acts or how:
                faults.append(f"{who}: a held push, which the loop words, "
                              "takes no `owed_act` or `owed_how`")
            continue
        if not acts:
            faults.append(f"{who}: no `owed_act`")
        elif len(acts) > 1:
            faults.append(f"{who}: {len(acts)} different `owed_act`s for one act")
        if not how:
            faults.append(f"{who}: no `owed_how`")
    return faults


def scratch_citations(text: str) -> list[tuple[int, str]]:
    """(1-based line number, the line stripped) of every plan line citing
    a scratch clone (SCRATCH_CITATION_RE), a done phase's section aside:
    its done-record cites the run's own work files there. The section runs
    from the phase's heading to the next heading at `###` or above, as
    plan_phases.phase_scope bounds it — parse_plan's body runs on through a
    `##` after the last phase, which is the plan's again. A plan that does
    not parse is scanned for the phases it yields, whole if none."""
    skip: set[int] = set()
    phases, _ = parse_plan(text)
    for phase in phases:
        if not phase.done:
            continue
        end = phase.line_no + 1
        for line in phase.body:
            if SECTION_HEADING_RE.match(line):
                break
            end += 1
        skip.update(range(phase.line_no, end))
    return [(n + 1, line.strip()) for n, line in enumerate(text.splitlines())
            if n not in skip and SCRATCH_CITATION_RE.search(line)]


def _cited_lines(hits: list[tuple[int, str]]) -> str:
    return "\n".join(f"- line {n}: {line}" for n, line in hits)


def scratch_details(lead: str, hits: list[tuple[int, str]]) -> str:
    """A `plan_doc` bail's details for a plan citing a scratch clone."""
    return (f"{lead} — another repository is cited as "
            "`github:<owner>/<Repo>`, never by a clone's path in "
            "`/work/scratch/` or `../scratch/`:\n" + _cited_lines(hits))


def unfenced(lines: list[str]) -> list[bool]:
    """Per line, whether it stands outside a fenced code block; a fence's
    own lines are inside it. A fence closes on a run of its own character
    at least as long as the one that opened it, alone on its line."""
    out: list[bool] = []
    fence: str | None = None
    for line in lines:
        match = FENCE_RE.match(line)
        if fence is None:
            if match:
                fence = match.group(1)
            out.append(match is None)
            continue
        out.append(False)
        if (match and match.group(1)[0] == fence[0]
                and len(match.group(1)) >= len(fence)
                and line.strip() == match.group(1)):
            fence = None
    return out


def incoming_rulings(text: str) -> tuple[str, tuple[int, str] | None, int,
                                         list[str]]:
    """What the fold takes from an incoming_rulings.md: its text, stripped
    of leading and trailing blank lines; its first heading outside a fenced
    block, as (1-based line number, the line), or None; how many rulings it
    holds, its top-level `- ` bullets outside a fence; and the slices those
    bullets say they come from, each once, in the order named."""
    lines = text.splitlines()
    outside = unfenced(lines)
    heading = next(((n + 1, line) for n, line in enumerate(lines)
                    if outside[n] and MD_HEADING_RE.match(line)), None)
    bullets = [line for n, line in enumerate(lines)
               if outside[n] and line.startswith("- ")]
    senders: list[str] = []
    for line in bullets:
        for number in RULING_FROM_RE.findall(line):
            if number not in senders:
                senders.append(number)
    kept = [n for n, line in enumerate(lines) if line.strip()]
    body = "\n".join(lines[kept[0]:kept[-1] + 1]) if kept else ""
    return body, heading, len(bullets), senders


def fold_into_rulings(plan: str, rulings: str) -> str | None:
    """`plan` with `rulings` at the end of its `## Requirements / rulings`
    section as it stands: after the section's last non-blank line, a blank
    line between, and before the heading that ends it — the next heading
    at `###` or above outside a fence (plan_phases.SECTION_HEADING_RE), where
    the digest stops reading the section too. None for a plan without the
    section."""
    lines = plan.splitlines()
    outside = unfenced(lines)
    start = next((n for n, line in enumerate(lines)
                  if outside[n] and RULINGS_HEADING_RE.match(line)), None)
    if start is None:
        return None
    end = next((n for n in range(start + 1, len(lines))
                if outside[n] and SECTION_HEADING_RE.match(lines[n])),
               len(lines))
    last = max(n for n in range(start, end) if lines[n].strip())
    tail = lines[end:]
    return "\n".join(lines[:last + 1] + [""] + rulings.splitlines()
                     + ([""] + tail if tail else [])) + "\n"


def rulings_said(count: int, senders: list[str]) -> str:
    """`2 rulings from slices 038, 041` — a fold's take, for its log line,
    its commit and `status`."""
    said = f"{count} ruling{'' if count == 1 else 's'}"
    if senders:
        said += (f" from slice{'s' if len(senders) > 1 else ''} "
                 + ", ".join(senders))
    return said


class Bailout(Exception):
    def __init__(self, reason: str, details: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.details = details


# ---------------------------------------------------------------------------
# The hand-backs. A `questions` verdict's plan_questions_rN.json and an
# `issues` or `questions` review's plan_review_rN.json are what the loop puts
# to the operator: each entry one ask of the exit's document.
# ---------------------------------------------------------------------------

_HANDBACK = {
    "plan-writer": ("questions", {"headline", "body", "options", "recommend",
                                  "proposal"}),
    "plan-reviewer": ("findings", {"class", "headline", "body", "options",
                                   "recommend", "proposal"}),
}


def read_handback(role: str, path: Path) -> tuple[list[dict], list[str]]:
    """(asks, faults) of a role's hand-back file. An entry is one ask: a
    decision where it gives `options` (with an optional `recommend`) or a
    `proposal`, a question otherwise. Of a review, a `blocking` finding must
    say its disposition, as a proposal or options, an `operator` one may
    leave the choice open, and an `advisory` one is left in the prose
    review; a review's ask keeps its `class`, which `is_gap` reads. Every
    ask is checked as asks.py will render it, so a hand-back without faults
    is a document that renders."""
    key, fields = _HANDBACK[role]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"{path.name} is not there"]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        return [], [f"{path.name} is no JSON: {e}"]
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [], [f'{path.name} is no {{"{key}": [...]}}']
    found: list[str] = []
    out: list[dict] = []
    scratch = asks.new_store("a hand-back")
    for n, item in enumerate(items, 1):
        who = f"{key} {n}"
        if not isinstance(item, dict):
            found.append(f"{who} is no object")
            continue
        unknown = sorted(set(item) - fields)
        if unknown:
            found.append(f"{who}: no field {', '.join(unknown)}")
            continue
        if role == "plan-reviewer":
            cls = item.get("class")
            if cls == "advisory":
                continue
            if cls not in FINDING_CLASSES:
                found.append(f"{who}: `class` is blocking, operator or "
                             f"advisory, not {cls!r}")
                continue
            if cls == "blocking" and not (item.get("proposal")
                                          or item.get("options")):
                found.append(f"{who}: a blocking finding says its "
                             "disposition, as a `proposal` or `options`")
                continue
        block = {k: item[k] for k in ("options", "recommend", "proposal")
                 if item.get(k) not in (None, "", [])}
        kind = "decision" if ("options" in block or "proposal" in block) \
            else "question"
        try:
            asks.append(scratch, kind, item.get("headline"), item.get("body"),
                        **block)
        except (asks_checks.AskError, AttributeError, TypeError) as e:
            found.append(f"{who}: {e}")
            continue
        ask = {"kind": kind, "headline": item["headline"],
               "body": item["body"], **block}
        if role == "plan-reviewer":
            ask["class"] = item["class"]
        out.append(ask)
    if not out and not found:
        found.append(f"{path.name} holds no {key[:-1]} that needs a ruling")
    return out, found


def review_findings(path: Path) -> list[dict]:
    """The findings of a review's hand-back file as its history row keeps
    them: each finding's `class` and `headline`, and whether it is a gap
    (`is_gap`); none where the file is not there or holds no `findings`
    list. The file as the reviewer last wrote it, faults and all — what the
    review found, not what reached the operator."""
    data = _read_json(path)
    items = data.get("findings") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [{"class": item.get("class"), "headline": item.get("headline"),
             "gap": is_gap(item)}
            for item in items if isinstance(item, dict)]


# ---------------------------------------------------------------------------
# Dispatch prompts. Role contracts live in the agent definitions; prompts
# carry only instance data — pointers into the slice folder, never relayed
# rulings or findings.
# ---------------------------------------------------------------------------

WRITER_INITIAL_PROMPT = """\
You are completing the plan for slice {slice_name}.
Slice folder: {slice_dir}

Read slice.md and plan.md there. plan.md's requirements/rulings section is
the operator's settled input — keep the operator's words in it verbatim.
Complete the plan per your contract: the phases (each opening with its
`Target:` line), ordering constraints, not-in-scope, attachments/ only where
an executor genuinely cannot derive the design, and verification.json's
outcome-level acceptance criteria.
{philosophy_line}{skill_line}{close_out_line}
Write your verdict to {verdict_path}, then commit everything to the spec
repo, the verdict with it (stage by name). Questions only the operator can
rule go to {questions_path} before the commit, shaped as your hand-back
section says, with verdict `questions`.
"""

WRITER_FIX_PROMPT = """\
{opening} Slice folder: {slice_dir}

Read {review_path} and plan.md — the rulings recorded in plan.md supersede
the review where they speak. Apply every ruling the plan does not yet
reflect and resolve every blocking finding the rulings do not overrule —
the reviewer and the operator state problems; the fix design is yours. This
is the only fix pass: no review follows it.
{philosophy_line}{skill_line}{close_out_line}
Write your verdict to {verdict_path}, then commit everything, the verdict
with it (stage by name). A finding the rulings leave genuinely unresolved
goes to {questions_path} before the commit, shaped as your hand-back section
says, with verdict `questions`.
"""

# The fix pass's opening: after the operator ruled on the review, or after a
# review of gaps alone, which reach the writer with no ruling
# (plan_state.json's `review_ruled`).
FIX_OPENING_RULED = """\
The operator has ruled on the plan-reviewer's findings on slice
{slice_name}'s plan."""
FIX_OPENING_GAPS = """\
The plan-reviewer's findings on slice {slice_name}'s plan are gaps that
need no ruling: they come to you without going to the operator."""
# The pass after rulings another slice's planning sent were folded in once
# the review was behind the plan (plan_state.json's `fold_pass`).
FIX_OPENING_FOLDED = """\
Rulings another slice's planning sent were folded into the rulings section
of slice {slice_name}'s plan.md after its review."""

WRITER_RESUME_NOTE = """\
An earlier pass paused on the questions in {questions_file}; plan.md's
rulings section now holds the answers. Continue that pass with them applied.
"""

REVIEWER_PROMPT = """\
Review the plan for slice {slice_name} — the full plan, in your one and
only round: no fix-verify loop follows; a finding with options goes to the
operator, a blocking gap straight to the one writer fix pass.
Slice folder: {slice_dir}
{philosophy_line}{skill_line}{close_out_line}{other_holds_line}

Write your review to {review_path}, the findings that need a ruling to
{findings_path}, shaped as your output section says, and your verdict to
{verdict_path}.
"""

# The reviewer's alone: the push holds the other slices in flight declare
# (PlanLoop._other_holds_line), one row per hold.
OTHER_HOLDS_LINE = """\
Push holds of the other slices in flight (each plan's `## Push holds`) —
commits each keeps unpushed in that repo until the operator pushes it:
{rows}"""

VERDICT_NUDGE_PROMPT = """\
Your session ended without writing a valid verdict file. Do not start new
work: if any of your work is uncommitted, commit it, then write your verdict
now to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}; outcome
must be one of {outcomes}).
"""

# A `questions` or `issues` hand-back that cannot go to the operator as it
# stands: its faults, for the one nudge before the bail.
HANDBACK_NUDGE_PROMPT = """\
Your hand-back {path} cannot go to the operator as it stands:
{faults}
Do not start new work: rewrite that file as your contract's hand-back
section shapes it, commit it (stage by name), and end.
"""

COMMIT_NUDGE_PROMPT = """\
Your session ended leaving uncommitted changes in the slice folder. Commit
them now (stage by name — the spec repo is a shared working tree). Do not
start new work.
"""

# Criteria owed after an act nobody worded for the operator (owed_faults):
# one nudge, and what is left is seeded from the `owed_after`.
OWED_NUDGE_PROMPT = """\
These criteria in {path} do not say what the operator is to do:
{faults}
Their words become the operator's action in the close-out report as you write
them. {contract} § verification.json says what `owed_act`, `owed_how` and
`owed_work` hold and which criteria carry them. Do not start new work: edit
only the `owed_` keys, commit the file (stage by name), and end.
"""

# A completed plan citing a scratch clone (scratch_citations): its lines,
# for the one nudge before the bail.
SCRATCH_NUDGE_PROMPT = """\
plan.md cites a scratch clone on these lines:
{lines}
A plan never cites a clone by its path, `/work/scratch/` or `../scratch/` and
the clone's name, with or without a path in it: those clones are this
environment's, and the run may start in another. Cite another
repository as `github:<owner>/<Repo>` — in a `Target:`, a push hold, a
driver ruling and prose alike — and a file in it as that plus its path in
the repo. Do not start new work: edit only those references in plan.md,
commit the slice folder (stage by name), and end.
"""


# ---------------------------------------------------------------------------
# Loop
# ---------------------------------------------------------------------------

class PlanLoop:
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

    # -- state ---------------------------------------------------------------

    def _save_state(self) -> None:
        """plan_state.json, and its whole copy in the run records."""
        self.state["updated_at"] = loop_basics._now_iso()
        tmp = self.state_path.with_suffix(".json.tmp")
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=2)
            f.write("\n")
        os.replace(tmp, self.state_path)
        self._run_records().write("plan_state.json", self.state)

    def _run_records(self) -> RunRecords:
        """The slice's run records (run_records.run_records_dir), opened at
        the loop's first write, which logs where they are kept or that none
        are; a write that fails is logged once."""
        if self._records is None:
            folder = run_records_dir(self.slice_dir)
            self._records = RunRecords(
                folder, lambda line: self.log(
                    f"[records] {line} — the loop goes on, and no later "
                    "failure is logged"))
            self.log(f"[records] run records kept in {folder}" if folder
                     else "[records] no run records kept: the installed "
                          "plugin's data folder cannot be told (no "
                          "installed_plugins.json key for it)")
        return self._records

    def _keep_start_facts(self) -> None:
        """At the loop's start, in the run records: the slice's card and
        title in its slice.json, and the project's file-class rules
        (`run_records.keep_project_rules`). Bookkeeping: it never holds up
        the loop."""
        def say(line: str) -> None:
            self.log(f"[records] {line}")

        try:
            records = self._run_records()
            run_records.keep_slice_facts(records, self.slice_dir,
                                         run_records.slice_card_and_title(self.slice_dir))
            try:
                cfg = project_config.load(self.repo_root)
            except project_config.ConfigError as e:
                say("the project's file-class rules not kept: "
                    + str(e).splitlines()[0])
            else:
                run_records.keep_project_rules(records, cfg)
        except Exception as e:
            say(f"the slice's facts not kept ({type(e).__name__}: {e})")

    def _keep_plan_size(self) -> None:
        """At the loop's clean end, the plan's size in slice.json
        (`plan_phases.plan_size`), over a size an earlier planning wrote."""
        try:
            size = plan_size(self.slice_dir)
            if size:
                run_records.keep_slice_facts(self._run_records(), self.slice_dir,
                                             {"plan": size})
        except Exception as e:
            self.log(f"[records] the plan's size not kept ({type(e).__name__}: {e})")

    def _keep_review_findings(self, path: Path, round_: int) -> None:
        """The findings of review round `round_`'s hand-back file
        (`review_findings`) on that round's plan-reviewer row, saved; a
        `go`, which writes no file, gives its row none."""
        findings = review_findings(path)
        if not findings:
            return
        for row in reversed(self.state.get("history") or []):
            if row.get("role") == "plan-reviewer" and row.get("round") == round_:
                row["findings"] = findings
                self._save_state()
                return

    def _record_exit(self, code: int) -> None:
        """The loop's exit, on disk as plan_state.json's `exit` — written
        last, whatever the exit: a detached loop's code reaches nobody else,
        and `wait` reads it. Nothing for a run refused before it owned the
        state, and nothing here may mask the exit."""
        if not self._owns_state:
            return
        at = loop_basics._now_iso()
        # The time the loop then stands stopped — a wait on the operator's
        # answers above all — is no time of the step it stopped in: its open
        # stretch is banked here, and the pass after it finishes it from that.
        with contextlib.suppress(Exception):
            if isinstance(self.state.get("progress"), list):
                self.state["progress"] = pilot_steps.bank(
                    self.state["progress"], at)
        self.state["exit"] = {"code": code, "ts": at, **self._exit_facts}
        try:
            self._save_state()
        except OSError as e:
            print(f"warning: the exit record was not written: {e}",
                  file=sys.stderr)

    def _record(self, role: str, round_: int, outcome: str, summary: str,
                session: str | None, duration_s: int,
                dispatch: dict | None = None) -> None:
        """A pass's history row, appended and saved. `ts` is when it ended;
        `dispatch` says when it began (`started_at`), the `model` and
        `effort` it ran on and a writer pass's `kind`; `plugin_version` is
        this process's."""
        dispatch = dispatch or {}
        self.state["history"].append({
            "ts": loop_basics._now_iso(), "role": role, "round": round_,
            "outcome": outcome, "summary": summary, "session": session,
            "transcript": _transcript_path(self.repo_root, session),
            "duration_s": duration_s,
            "started_at": dispatch.get("started_at"),
            "plugin_version": self._plugin_version,
            "model": dispatch.get("model"), "effort": dispatch.get("effort"),
            **({"kind": dispatch["kind"]} if dispatch.get("kind") else {}),
        })
        self._save_state()

    def _debrief(self, role: str, round_: int, duration_s: int,
                 verdict=None) -> None:
        """The pass's entry in the plan's debrief file (debrief.py), under
        the step in `progress` it ran under."""
        debrief.record(self.debrief_path, self.state.get("progress"), role,
                       round_, duration_s, verdict=verdict)

    def _progress(self, edit) -> None:
        """`edit` applied to plan_state.json's `progress` — the steps the
        loop's `wait` publishes to Pilot (pilot_progress) — and saved when it
        changed it."""
        steps = self.state.get("progress")
        if not isinstance(steps, list):
            return
        edited = edit(steps)
        if edited != steps:
            self.state["progress"] = edited
            self._save_state()

    def _progress_start(self, kind: str, round_: int, label: str) -> None:
        """The pass's step active, the one before it done, with the time it
        started for `wait`'s `running` line. A questions or review exit
        leaves it active: the rerun's next pass finishes it. A pass's step
        takes the why waiting in plan_state.json's `why_next` (`_why_next`)
        and carries it from round 2 on: each pass opens a round of its own."""
        code = pilot_steps.step_code(kind, round_)
        label += f" {round_}" if round_ >= 2 else ""
        started = loop_basics._now_iso()
        why = self.state.pop("why_next", None)
        if round_ < 2:
            why = None
        self._progress(
            lambda steps: pilot_steps.start(steps, code, label, started,
                                            why, loop=pilot_steps.PLAN))
        self._save_state()

    def _add_conversation(self, sid: str) -> bool:
        """Session `sid` among the active step's conversations — the pass's,
        from the moment its session is noted (AIWF-188). Whether the list
        changed; the caller saves the state, so the next `wait` publishes
        it."""
        steps = self.state.get("progress")
        if not isinstance(steps, list):
            return False
        edited = pilot_steps.add_conversation(steps, None, sid)
        if edited == steps:
            return False
        self.state["progress"] = edited
        return True

    def _log_last_written(self) -> str | None:
        """When plan_log.txt was last written, as ISO text — None with no
        log."""
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return None
        return datetime.fromtimestamp(mtime).astimezone().isoformat()

    def _why_next(self, why: str) -> None:
        """`why` as the line the next pass opens with — what ended this one
        unsettled — kept in plan_state.json's `why_next` until that pass's
        step starts (`_progress_start`); the last one set stands."""
        line = pilot_steps.clip_why(why)
        if line is not None:
            self.state["why_next"] = line
            self._save_state()

    def _seed_progress(self) -> list[dict]:
        """The loop's steps as far as they are known, each with its kind in
        the plan (pilot_steps.PLAN): the grounding first, always and done
        — the stage's session grounded the slice before it launched the loop
        (`progress`) — then the writer's pass unless the loop enters at
        review with no pass behind it (a reset re-plan), then the review. A
        state from an older plugin has its first passes done where its
        counts say they ran."""
        state, plan = self.state, pilot_steps.PLAN
        steps = [pilot_steps.make_step("ground", STEP_LABELS["ground"],
                                       pilot_steps.DONE, loop=plan)]
        if not (state["phase"] == "reviewing" and not state["writer_rounds"]):
            steps.append(pilot_steps.make_step(
                "write", STEP_LABELS["write"],
                pilot_steps.DONE if state["writer_rounds"] >= 1
                else pilot_steps.PENDING, loop=plan))
        steps.append(pilot_steps.make_step(
            "review", STEP_LABELS["review"],
            pilot_steps.DONE if state["review_rounds"] >= 1
            else pilot_steps.PENDING, loop=plan))
        return steps

    def _emit(self, line: str) -> None:
        if self._log_file is None:
            self._log_file = open(self.log_path, "a", buffering=1)
        self._log_file.write(line + "\n")
        if self.verbose:
            print(line, flush=True)

    def log(self, msg: str) -> None:
        self._emit(f"[{_now_hms()}] {msg}")

    def announce(self, msg: str) -> None:
        """One terse timestamped stdout line per major transition — the
        caller's window into the loop. Job starts and landings only."""
        print(f"[{_now_hms()}] {msg}", flush=True)

    # -- git (spec repo, scoped to the slice folder) -------------------------

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.slice_dir), *args],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise Bailout(
                "protocol_failure",
                details=f"git {' '.join(args)} failed:\n{result.stderr.strip()}",
            )
        return result.stdout.strip()

    def git_raw(self, *args: str) -> str:
        """`git` with its stdout as git wrote it, for porcelain status: its
        first entry opens on the status column, blank for a change only in
        the work tree, and `git`'s strip would cut that entry's path by its
        first character. A failure bails as `git`'s does."""
        result = subprocess.run(
            ["git", "-C", str(self.slice_dir), *args],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise Bailout(
                "protocol_failure",
                details=f"git {' '.join(args)} failed:\n{result.stderr.strip()}",
            )
        return result.stdout

    def _slice_dirty(self) -> bool:
        return bool(self._slice_dirty_paths())

    def _slice_dirty_paths(self) -> list[str]:
        """Changed paths under the slice dir, excluding the loop's own files
        and an incoming_rulings.md: its sender commits it, and one another
        session is still writing is neither this loop's work nor its
        writer's (`_fold_incoming` leaves it until it is committed).

        Uses -z so paths carrying spaces or quotes parse exactly; a rename or
        copy entry is followed by its origin path, which is consumed and
        ignored (the destination alone decides dirtiness).
        """
        raw = self.git_raw("status", "--porcelain", "-z", "--",
                           str(self.slice_dir))
        entries = [e for e in raw.split("\0") if e]
        dirty: list[str] = []
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            # "XY path": two status columns then a space, then the path.
            status, path = entry[:2], entry[3:]
            if status[0] in ("R", "C"):
                i += 1  # skip the origin path of a rename/copy
            if PurePosixPath(path).name not in (LOOP_OWNED_FILES | RENDERED_FILES
                                                | {INCOMING_RULINGS}):
                dirty.append(path)
        return dirty

    def _spec_root(self) -> str:
        """The spec repo's root — asked only by the bails that name it."""
        return self.git("rev-parse", "--show-toplevel")

    def _current_branch(self) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD")

    def _push_spec(self) -> None:
        """Push the spec repo (spec_repo_push.push_spec) — after each commit of the
        loop's there and after each session it dispatched returns — and keep
        plan_state.json's `spec_unpushed` as the answer leaves it, logged
        when its story changes. Permitted only where `push.enabled`, read
        afresh from the code repo's `.aiworkflowrc`, is on and the launch
        carries `--spec-push`; refused, nothing is pushed and the refusal is
        the record's error. What is pushed is plan_state.json's `base`,
        never the branch the tree stands on. Never raises."""
        try:
            refused = spec_repo_push.spec_push_refusal(self.repo_root,
                                                       self.spec_push)
            root = Path(self._spec_root())
            base = self.state.get("base") or None
            previous = self.state.get("spec_unpushed")
            record = spec_repo_push.push_spec(
                root, refused=refused,
                previous=previous if isinstance(previous, dict) else None,
                branch=base)
            changed, line = spec_repo_push.settle_spec_push(self.state, record,
                                                            root, base)
            if changed:
                self._save_state()
            if line:
                self.log(line)
        except Exception as e:
            why = (e.details if isinstance(e, Bailout)
                   else f"{type(e).__name__}: {e}")
            self.log(f"[spec-push] not attempted: {why}")

    def _base_branch(self) -> str:
        """The branch the spec repo was on when this loop first ran, recorded
        in plan_state.json. A `phase/` branch is never it: that one is a run
        loop's, left checked out where that run bailed, and planning onto it
        would commit this slice's plan into another slice's work."""
        if not self.state.get("base"):
            cur = self._current_branch()
            if cur.startswith("phase/"):
                raise Bailout(
                    "blocked",
                    details=f"the spec repo {self._spec_root()} is on {cur}, "
                            "a phase branch — a run loop's, left there when "
                            "it bailed; check out its base branch there and "
                            "rerun")
            self.state["base"] = cur
            self._save_state()
        return self.state["base"]

    def _assert_on_base(self) -> None:
        """The spec repo must still be on that branch before every dispatch
        and before the loop's own commit. The tree is shared with every
        parallel session — another plan loop, a run loop, the operator's own
        — so whichever branch it sits on is where this slice's plan,
        verification.json and close-out entries land. No loop moves it (a
        run loop's phase on it works in a worktree of its own), so a tree off
        its base is a hand checkout, or a run loop of a plugin before 0.9.93,
        which still branched it in place."""
        base = self._base_branch()
        cur = self._current_branch()
        if cur != base:
            raise Bailout(
                "blocked",
                details=f"the spec repo {self._spec_root()} is on {cur}, not "
                        f"{base} — a hand checkout, or a run loop of a plugin "
                        "before 0.9.93, left it there; check out "
                        f"{base} there and rerun")

    def _assert_current(self, plugin: bool = True) -> None:
        """The run loop's guards, in this loop's bail vocabulary: the
        installed plugin — the one the agent about to run loads — is this
        loop's, and verification.json holds no key this loop would ignore.
        Before the run, before every dispatch, and (keys only) before the
        exit-0 seed reads the file."""
        try:
            if plugin:
                said = assert_plugin_current(
                    Path(__file__).name,
                    " (a plan loop rerun resumes from plan_state.json on its "
                    "own)")
                if said and not self._checkout_logged:
                    self._checkout_logged = True
                    self.log(f"[plugin] {said}")
            assert_verification_keys(self.slice_dir)
        except loop_errors.Bailout as e:
            raise Bailout(e.reason, details=e.details) from None

    # -- session spawning ----------------------------------------------------

    def _nudge(self, prompt: str, session_id: str, label: str,
               role: str) -> None:
        """One resume of the session; the nudge over, the spec repo is
        pushed (`_push_spec`) — what the nudged session committed there, a
        hand-back fixed, goes out with it."""
        self.log(f"{label} nudging the session (resume)")
        with spec_repo_push.pushing_after(self._push_spec):
            try:
                self._assert_current()
                _, result = kc_session.run_kc_session(
                    prompt=prompt, cwd=str(self.repo_root),
                    timeout=NUDGE_TIMEOUT, resume_session=session_id,
                    extra_env=SPAWN_ENV, flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                )
            except subprocess.TimeoutExpired:
                self.log(f"{label} nudge timed out")
                return
            self._halt_at_limit(result, f"in a nudge of the {label} session")

    @staticmethod
    def _halt_at_limit(result, where: str) -> None:
        """Halt where the account's usage limit ended the session, as the run
        loop does (`loop_halts.UsageLimitHalt`) — the session limit too, which
        this loop has no wait for."""
        limit = (loop_halts.usage_limit_notice(result)
                 or loop_halts.session_limit_notice(result))
        if limit is not None:
            raise loop_halts.UsageLimitHalt(where, limit)

    def _philosophy_line(self) -> str:
        """The project's change-discipline pointer, carried by every
        dispatch the way the run loop's dispatches carry it (PHILOSOPHY_LINE)
        — the planners bind phases and criteria to the same rules execution
        is held to. The loop reads the config for nothing else, and
        preflight owns validating it, so a missing or broken config degrades
        to no line rather than a dead planning loop."""
        if self._philosophy is None:
            try:
                doc = project_config.load(self.repo_root).design_philosophy
            except project_config.ConfigError:
                doc = None
            self._philosophy = (
                PHILOSOPHY_LINE.format(philosophy=doc) if doc else "")
        return self._philosophy

    def _skill_line(self, label: str) -> str:
        """The skills slice.md and plan.md name, resolved to their installed
        files (SKILL_LINE, the run loop's) — the planners see no skill
        listing either. Read at each dispatch: the writer may name one the
        reviewer then needs. This loop's close-out line carries no newline of
        its own, so a blank line closes the list before it."""
        text = ""
        for name in ("slice.md", "plan.md"):
            try:
                text += (self.slice_dir / name).read_text() + "\n"
            except OSError:
                pass
        skills = resolve_skills(text)
        if not skills:
            return ""
        self.log(f"{label} {skills_named(skills)}")
        return skill_line(skills, "this slice") + "\n"

    def _other_holds_line(self, label: str) -> str:
        """The push holds of every other slice in flight — pending
        (`slices/NNN_slug`) or being planned (`slices/backlog/NNN_slug`) —
        for the review. A scratch clone is one per repo, shared by every
        slice that targets it; another slice's held commits sit in it
        unpushed, so a plan that targets or holds that clone without an
        ordering constraint builds on them. The reviewer is the one check
        that sees this plan and the others together. A plan's malformed
        holds are its own loops' to report; this lists what parses. The
        close-out line carries no newline of its own, so a blank line opens
        the block."""
        slices = self.slice_dir.parent
        if slices.name == "backlog":
            slices = slices.parent
        folders: list[Path] = []
        for parent in (slices, slices / "backlog"):
            try:
                folders += [d for d in parent.iterdir()
                            if SLICE_FOLDER_RE.match(d.name) and d.is_dir()
                            and d != self.slice_dir]
            except OSError:
                pass
        rows: list[str] = []
        holders = 0
        for folder in sorted(folders,
                             key=lambda d: d.relative_to(slices).as_posix()):
            try:
                holds, _ = parse_push_holds((folder / "plan.md").read_text())
            except (OSError, UnicodeDecodeError):
                continue
            name = folder.relative_to(slices).as_posix()
            rows += [f"- {name}: {target} — {why}" for target, why in holds]
            holders += bool(holds)
        if not rows:
            return ""
        self.log(f"{label} other slices' push holds — {len(rows)} from "
                 f"{holders} slice(s)")
        return "\n\n" + OTHER_HOLDS_LINE.format(rows="\n".join(rows))

    def _spawn(self, role: str, prompt: str, verdict_path: Path,
               round_: int, kind: str | None = None) -> dict:
        """Run one fresh session; return its validated verdict. A session
        failure, invalid verdict (after one nudge), or dirty slice folder
        (after one nudge) is a bail-out — the loop has no fallback driver.
        The spec tree is asserted on its base first: an agent dispatched onto
        someone else's branch commits the plan there. The session over, ruled
        or bailing, the spec repo is pushed (`_push_spec`): what it committed
        there goes out with it. `kind` is a writer pass's, for its row
        (`_writer_pass`)."""
        with spec_repo_push.pushing_after(self._push_spec):
            return self._spawn_session(role, prompt, verdict_path, round_,
                                       kind)

    def _spawn_session(self, role: str, prompt: str, verdict_path: Path,
                       round_: int, kind: str | None = None) -> dict:
        """`_spawn`'s session and its ruling, under plan_state.json's
        `in_flight` from the dispatch's first seconds to its ruling: the
        pass's role, round, verdict file, when it began, what it runs on and
        its kind, and its session once the loop learns it (AIWF-188) — as
        the run loop's `in_flight`, for a reader of the state while the pass
        runs; never reattached, so it goes with the pass however it ends."""
        try:
            return self._spawn_ruled(role, prompt, verdict_path, round_, kind)
        finally:
            if self.state.get("in_flight") is not None:
                self.state["in_flight"] = None
                self._save_state()

    def _spawn_ruled(self, role: str, prompt: str, verdict_path: Path,
                     round_: int, kind: str | None = None) -> dict:
        label = f"[{role} r{round_}]"
        model, effort = MODELS[role]
        dispatch = {"started_at": None, "model": model, "effort": effort,
                    "kind": kind}

        def _note_session(sid: str) -> None:
            # The pass's session on its step and in the in-flight record
            # from the round's start, saved for the next `wait`.
            self.log(f"{label} session {sid} — transcript "
                     f"{_transcript_path(self.repo_root, sid)}")
            changed = self._add_conversation(sid)
            in_flight = self.state.get("in_flight")
            if in_flight is not None and in_flight.get("session") != sid:
                in_flight["session"] = sid
                changed = True
            if changed:
                self._save_state()

        t0 = time.monotonic()
        try:
            self._assert_on_base()
            self._assert_current()
            self.log(f"{label} session starting")
            verdict_path.unlink(missing_ok=True)
            dispatch["started_at"] = loop_basics._now_iso()
            self.state["in_flight"] = {
                "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": None,
                **dispatch}
            self._save_state()
            returncode, result = kc_session.run_kc_session(
                prompt=prompt, cwd=str(self.repo_root),
                timeout=TIMEOUTS[role], agent=role, model=model,
                effort=effort, extra_env=SPAWN_ENV,
                flags=spawn_flags(role, self.log),
                progress=lambda line: self._emit(f"    {label} {line}"),
                on_session=_note_session,
            )
        except subprocess.TimeoutExpired:
            self._debrief(role, round_, TIMEOUTS[role])
            raise Bailout("timeout",
                          details=f"{role} exceeded {TIMEOUTS[role]}s") from None
        duration_s = int(time.monotonic() - t0)
        session_id = result.session_id
        self._session = session_id

        def _valid(v: dict | None) -> bool:
            return v is not None and v.get("outcome") in VERDICTS[role]

        nudged = False
        verdict = _read_json(verdict_path)
        if not _valid(verdict):
            self._halt_at_limit(result, f"in the {label} session")
        if not _valid(verdict) and session_id:
            self._nudge(
                VERDICT_NUDGE_PROMPT.format(
                    verdict_path=verdict_path,
                    outcomes=sorted(VERDICTS[role])),
                session_id, label, role)
            nudged = True
            verdict = _read_json(verdict_path)
            if _valid(verdict):
                returncode = 0
        # The pass's entry, whatever comes of its verdict below.
        self._debrief(role, round_, duration_s, verdict)
        if returncode != 0 or not _valid(verdict):
            raise Bailout(
                "protocol_failure",
                details=_protocol_failure_detail(
                    role, returncode, verdict, verdict_path.name,
                    _valid(verdict), nudged),
            )

        if self._slice_dirty():
            if session_id:
                self._nudge(COMMIT_NUDGE_PROMPT, session_id, label, role)
            dirty = self._slice_dirty_paths()
            if dirty:
                raise Bailout(
                    "protocol_failure",
                    details=f"{role} left the slice folder uncommitted"
                            + (" after a commit nudge" if session_id else "")
                            + ": " + ", ".join(dirty),
                )

        outcome = verdict["outcome"]
        self.log(f"{label} → {outcome}: {verdict.get('summary', '')[:160]}")
        # The row names the session from here on; the same save drops the
        # in-flight record.
        self.state["in_flight"] = None
        self._record(role, round_, outcome, verdict.get("summary", ""),
                     session_id, duration_s, dispatch=dispatch)
        return verdict

    # -- a ruling from a sibling slice (AIWF-169) ------------------------------

    def _fold_incoming(self, before: str) -> dict | None:
        """Fold <slice>/incoming_rulings.md, where its sender committed it,
        into the end of plan.md's rulings section (`fold_into_rulings`),
        delete it, and commit the two by name — `git rm` of the file, the
        plan added, a commit of those paths alone, so nothing another
        session staged in the shared tree rides along — then push. An
        untracked or modified file is a session still writing it: left this
        time, logged. An empty one is deleted and committed, nothing folded.
        A heading in the file, or a plan without the section, bails before
        anything is written. Each fold is a row of plan_state.json's
        `folded_rulings`; `before` names what it came before — the next
        writer pass, or the exit. The row, when rulings were folded."""
        path = self.slice_dir / INCOMING_RULINGS
        if not path.exists():
            return None
        status = self.git("status", "--porcelain", "-z", "--ignored",
                          "--untracked-files=all", "--", str(path))
        if status:
            how = {"??": "is untracked", "!!": "is ignored by git"}.get(
                status[:2], f"has uncommitted changes ({status[:2].strip()})")
            self.log(f"[rulings] {INCOMING_RULINGS} {how} — left alone this "
                     "time: the loop folds only a file its sender committed")
            return None
        try:
            text = path.read_text(encoding="utf-8")
            plan = self.plan_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise Bailout("protocol_failure",
                          details=f"{path} could not be folded: {e}") from None
        rulings, heading, count, senders = incoming_rulings(text)
        if heading is not None:
            raise Bailout(
                "protocol_failure",
                details=f"{path} holds a Markdown heading on line "
                        f"{heading[0]}: `{heading[1].strip()}` — its text "
                        "joins plan.md's rulings section as it stands, and a "
                        "heading breaks the plan's sections. Its rulings are "
                        "bullets, what one quotes of a card under it as a "
                        "blockquote indented two spaces: rewrite it, commit "
                        "it and rerun")
        folded = fold_into_rulings(plan, rulings) if rulings else plan
        if folded is None:
            raise Bailout(
                "protocol_failure",
                details=f"{self.plan_path} has no `## Requirements / rulings` "
                        f"section for {path} to fold into — restore it and "
                        "rerun")
        self._assert_on_base()
        paths = [str(path)]
        if rulings:
            self.plan_path.write_text(folded, encoding="utf-8")
            paths.append(str(self.plan_path))
        path.unlink()
        self.git("rm", "-q", "--", str(path))
        if rulings:
            self.git("add", "--", str(self.plan_path))
        said = rulings_said(count, senders)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: fold {said} into plan.md's rulings"
                 if rulings else
                 f"slice {self.slice_num}: drop an empty {INCOMING_RULINGS}",
                 "--", *paths)
        sha = self.git("rev-parse", "HEAD")
        row = {"ts": loop_basics._now_iso(), "commit": sha, "rulings": count,
               "from": senders, "before": before}
        self.state.setdefault("folded_rulings", []).append(row)
        self._save_state()
        if rulings:
            self.log(f"[rulings] {INCOMING_RULINGS} folded into plan.md's "
                     f"rulings section before {before}: {said} — commit "
                     f"{sha[:12]}")
        else:
            self.log(f"[rulings] {INCOMING_RULINGS} is empty — deleted, "
                     f"nothing folded — commit {sha[:12]}")
        self._push_spec()
        return row if rulings else None

    def _leave_the_pass(self, phase: str, rounds: dict) -> None:
        """A pass whose session a usage limit ended, left for the rerun: the
        round it drew given back from `rounds`, as they stood before it,
        unless the pass was over and `phase` moved on; and what it left
        uncommitted in the slice folder on the exit's record as `left`, which
        the rerun's refusal over a dirty folder passes."""
        if self.state["phase"] == phase:
            self.state.update(rounds)
        try:
            left = self._slice_dirty_paths()
        except Bailout as e:   # git's; the halt stands without it
            self.log("warning: what the pass left uncommitted is not known: "
                     f"{' '.join(e.details.split())[:300]}")
            return
        if left:
            self._exit_facts["left"] = left
            self.log("left uncommitted by the pass, for the rerun's: "
                     + ", ".join(left))

    # -- passes --------------------------------------------------------------

    def _writer_paths(self) -> tuple[int, Path, Path]:
        self.state["writer_rounds"] += 1
        w = self.state["writer_rounds"]
        self._save_state()
        return (w, self.slice_dir / f"plan_writer_result_r{w}.json",
                self.slice_dir / f"plan_questions_r{w}.json")

    def _writer_pass(self, initial: bool) -> None:
        # A sibling's ruling joins plan.md before the pass reads it — past
        # the halt check, before the round is drawn: a fold that bails
        # spends none.
        self._fold_incoming(f"plan-writer r{self.state['writer_rounds'] + 1}")
        w, verdict_path, questions_path = self._writer_paths()
        self._progress_start("write", w, STEP_LABELS["write"])
        if initial:
            prompt = WRITER_INITIAL_PROMPT.format(
                slice_name=self.slice_name, slice_dir=self.slice_dir,
                philosophy_line=self._philosophy_line(),
                skill_line=self._skill_line(f"[plan-writer r{w}]"),
                close_out_line=dispatch_line(self.report_path),
                verdict_path=verdict_path, questions_path=questions_path)
        else:
            review_path = (self.slice_dir /
                           f"plan_review_r{self.state['pending_review']}.md")
            # A state from before the gaps' route has no `review_ruled`:
            # its review went to the operator whole.
            opening = (FIX_OPENING_RULED if self.state.get("review_ruled", True)
                       else FIX_OPENING_GAPS)
            if self.state.get("fold_pass"):
                opening = FIX_OPENING_FOLDED
            prompt = WRITER_FIX_PROMPT.format(
                opening=opening.format(slice_name=self.slice_name),
                slice_name=self.slice_name, slice_dir=self.slice_dir,
                philosophy_line=self._philosophy_line(),
                skill_line=self._skill_line(f"[plan-writer r{w}]"),
                close_out_line=dispatch_line(self.report_path),
                review_path=review_path, verdict_path=verdict_path,
                questions_path=questions_path)
        if self.state.get("pending_questions"):
            prompt += "\n" + WRITER_RESUME_NOTE.format(
                questions_file=self.state["pending_questions"])

        # The pass's kind, for its row: the plan's first writing, the fix
        # pass after a review, or the pass that folds in a sibling's ruling
        # once the review is behind the plan. A pass after the writer's own
        # questions is the kind of the pass that asked them.
        kind = ("first" if initial
                else "fold" if self.state.get("fold_pass") else "review-fix")
        self.announce(f"plan-writer r{w}"
                      + ("" if initial else " (fix pass)"))
        verdict = self._spawn("plan-writer", prompt, verdict_path, w,
                              kind=kind)
        if verdict["outcome"] == "questions":
            entries = self._handback("plan-writer", questions_path, w)
            self.state.update(pending_questions=str(questions_path),
                              phase="questions")
            self._save_state()
            self._why_next(QUESTIONS_WHY)
            self._exit_questions(entries, w, initial)
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", details=verdict.get("summary", ""))
        # The initial pass goes to its one review; the fix pass completes
        # the plan — no confirming review, the operator's read follows.
        self.state.update(pending_questions=None,
                          phase="reviewing" if initial else "done")
        self.state.pop("fold_pass", None)
        self._save_state()
        self._check_scratch(w)
        self._check_owed(w)

    def _read_scratch(self) -> list[tuple[int, str]]:
        """plan.md's scratch citations; an unreadable plan is the GO
        check's to report."""
        try:
            return scratch_citations(self.plan_path.read_text())
        except OSError:
            return []

    def _check_scratch(self, round_: int) -> None:
        """A completed plan citing a scratch clone goes back to the writer's
        session once, then bails `plan_doc`. Run after the pass's state is
        saved: a rerun once plan.md is fixed by hand takes the next pass."""
        hits = self._read_scratch()
        if not hits:
            return
        label = f"[plan-writer r{round_}]"
        nudged = False
        if self._session:
            self.log(f"{label} plan.md cites a scratch path: {len(hits)} "
                     "line(s)")
            self._nudge(SCRATCH_NUDGE_PROMPT.format(lines=_cited_lines(hits)),
                        self._session, label, "plan-writer")
            nudged = True
            dirty = self._slice_dirty_paths()
            if dirty:
                raise Bailout(
                    "protocol_failure",
                    details="plan-writer left the slice folder uncommitted "
                            "after its scratch nudge: " + ", ".join(dirty))
            hits = self._read_scratch()
        if hits:
            raise Bailout("plan_doc", details=scratch_details(
                "plan.md cites a scratch clone"
                + (" after a nudge" if nudged else ""), hits))

    def _owed_faults(self) -> list[str]:
        """`owed_faults` of the plan as it stands; an unreadable plan is the
        GO check's to report."""
        try:
            holds, _ = parse_push_holds(self.plan_path.read_text())
        except OSError:
            holds = []
        return owed_faults(self._criteria(),
                           {_target_key(target) for target, _ in holds})

    def _check_owed(self, round_: int) -> None:
        """Criteria that do not word the act they are owed after go back to
        the writer's session once. What is still missing is logged, never a
        bail: the seed then heads the action by its `owed_after`."""
        faults = self._owed_faults()
        if not faults or not self._session:
            return
        label = f"[plan-writer r{round_}]"
        self.log(f"{label} verification.json: {len(faults)} fault(s) in what "
                 "the operator is asked to do")
        self._nudge(OWED_NUDGE_PROMPT.format(
            path=self.slice_dir / "verification.json",
            faults="\n".join(f"- {fault}" for fault in faults),
            contract=PLAN_TEMPLATE_DOC),
            self._session, label, "plan-writer")
        dirty = self._slice_dirty_paths()
        if dirty:
            raise Bailout(
                "protocol_failure",
                details="plan-writer left the slice folder uncommitted after "
                        "its owed-action nudge: " + ", ".join(dirty))
        for fault in self._owed_faults():
            self.log(f"{label} not worded after a nudge: {fault}")

    def _review_round(self) -> None:
        self.state["review_rounds"] += 1
        r = self.state["review_rounds"]
        self._save_state()
        self._progress_start("review", r, STEP_LABELS["review"])
        review_path = self.slice_dir / f"plan_review_r{r}.md"
        findings_path = self.slice_dir / f"plan_review_r{r}.json"
        verdict_path = self.slice_dir / f"plan_review_result_r{r}.json"
        prompt = REVIEWER_PROMPT.format(
            slice_name=self.slice_name, slice_dir=self.slice_dir,
            philosophy_line=self._philosophy_line(),
            skill_line=self._skill_line(f"[plan-reviewer r{r}]"),
            close_out_line=dispatch_line(self.report_path),
            other_holds_line=self._other_holds_line(f"[plan-reviewer r{r}]"),
            review_path=review_path, findings_path=findings_path,
            verdict_path=verdict_path)

        self.announce(f"plan-reviewer r{r}")
        verdict = self._spawn("plan-reviewer", prompt, verdict_path, r)
        if verdict["outcome"] == "go":
            self.state.update(pending_review=r, phase="done")
            self._save_state()
            return
        # issues / questions: the findings that need a ruling are the
        # operator's, as one document; a gap needs none, and the one writer
        # fix pass closes it with the rulings. A review of gaps alone goes on
        # to that pass with no exit. There is no fix-verify loop.
        try:
            entries = self._handback("plan-reviewer", findings_path, r)
        finally:
            self._keep_review_findings(findings_path, r)
        self._why_next("; ".join(e["headline"].strip().rstrip(".")
                                 for e in entries))
        rulings = [e for e in entries if not is_gap(e)]
        gaps = len(entries) - len(rulings)
        if gaps:
            self.log(f"[plan-reviewer r{r}] {gaps} gap(s) need no ruling — "
                     "the writer's fix pass closes them")
        self.state.update(pending_review=r, review_ruled=bool(rulings),
                          phase="adjudicating" if rulings else "fixing")
        self._save_state()
        if rulings:
            self._exit_adjudication(rulings, r)

    # -- the hand-backs: what goes to the operator ---------------------------

    def _handback(self, role: str, path: Path, round_: int) -> list[dict]:
        """The asks a `questions` or `issues` verdict's hand-back file puts,
        each checked as asks.py will render it. A file with faults gets one
        nudge to the session that wrote it, then a bail: an ask the operator
        cannot be shown is a stop nobody can answer."""
        label = f"[{role} r{round_}]"
        entries, faults = read_handback(role, path)
        nudged = False
        if faults and self._session:
            self.log(f"{label} hand-back {path.name}: {len(faults)} fault(s)")
            self._nudge(HANDBACK_NUDGE_PROMPT.format(
                path=path, faults="\n".join(f"- {f}" for f in faults)),
                self._session, label, role)
            nudged = True
            dirty = self._slice_dirty_paths()
            if dirty:
                raise Bailout(
                    "protocol_failure",
                    details=f"{role} left the slice folder uncommitted after "
                            "its hand-back nudge: " + ", ".join(dirty))
            entries, faults = read_handback(role, path)
        if faults:
            raise Bailout(
                "protocol_failure",
                details=f"{role}'s hand-back {path.name} cannot go to the "
                        "operator" + (" after a nudge" if nudged else "")
                        + ":\n" + "\n".join(f"- {f}" for f in faults))
        return entries

    # -- the exit-0 gate -----------------------------------------------------

    def _verify_review_on_file(self) -> None:
        """Exit 0 is refused without a reviewer verdict on file: the review
        is the only check of the plan against slice.md. The exit-0 path
        re-reads the verdict from disk rather than trusting its own state."""
        r = self.state.get("pending_review") or self.state["review_rounds"]
        verdict = _read_json(
            self.slice_dir / f"plan_review_result_r{r}.json")
        if not verdict or verdict.get("outcome") not in \
                VERDICTS["plan-reviewer"]:
            raise Bailout(
                "protocol_failure",
                details=f"phase is done but plan_review_result_r{r}.json "
                        "does not hold a reviewer verdict — exit 0 is "
                        "refused without the review on file")

    def _verify_plan_parses(self) -> None:
        """The GO'd plan must be the queue run_loop.py can drive, citing no
        scratch clone (scratch_citations)."""
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_doc",
                          details=f"plan.md unreadable at GO: {e}") from None
        phases, errors = parse_plan(text)
        if errors:
            raise Bailout(
                "plan_doc",
                details="the GO'd plan does not parse as a phase queue:\n"
                        + "\n".join(f"- {e}" for e in errors))
        if not phases:
            raise Bailout("plan_doc",
                          details="the GO'd plan contains no "
                                  "`### P<id> — <title>` phases")
        hits = scratch_citations(text)
        if hits:
            raise Bailout("plan_doc", details=scratch_details(
                "the GO'd plan cites a scratch clone", hits))
        self._verify_environment(phases, text)

    def _verify_environment(self, phases: list, text: str) -> None:
        """The GO'd plan's Target repos must not call a tool container this
        pod does not run, nor the host declare a service it does not run
        (another Target repo's are named to the fix round of a gate gone
        red there) (`run_needs.tools_check` and `run_needs.services_check`,
        the run loop's own startup checks), nor a secret it does not have
        (`secrets_check`, this loop's alone) — asked now, while the slice is
        with the operator, rather than when the run loop starts it. A Target maps to
        its repo as `_held_repo_name` maps it, without kc; a GitHub target
        not cloned yet is skipped (the run loop checks its clone)."""
        roots = [root for phase in phases
                 if not phase.done and phase.target
                 and (root := self._target_root(phase.target)) is not None]
        rulings, _ = parse_rulings(text)
        resolved = []
        for ruling in rulings:
            if ruling.kind == "merge":   # a phase, not a target
                continue
            root = self._target_root(ruling.target)
            if root is not None:
                kind = ("sibling" if is_repo_path(ruling.target)
                        else "project")
                resolved.append((ruling, ResolvedTarget(
                    ruling.target, kind, root, None, root)))
        relaunch = "rerun the plan loop once the environment runs them"
        details = run_needs.tools_check(roots, resolved, self.repo_root,
                                        self.log, relaunch=relaunch)
        if details:
            raise Bailout("missing_tools", details=details)
        details = run_needs.services_check(roots, resolved, self.repo_root,
                                           self.log, relaunch=relaunch)
        if details:
            raise Bailout("missing_services", details=details)
        details = secrets_check(resolved, self.repo_root, "rerun the plan "
                                "loop once the environment has them")
        if details:
            raise Bailout("missing_secrets", details=details)

    def _target_root(self, target: str) -> Path | None:
        """The repo a Target lands in, as `_held_repo_name` reads it — None
        for a GitHub target whose clone is not on disk."""
        if github_target.is_github(target):
            try:
                path = github_target.clone_path(target)
            except ValueError:
                return None
            return path if path.is_dir() else None
        if target.startswith("/"):
            return Path(target)
        if target.startswith("../"):
            return (self.repo_root / target).resolve()
        return self.repo_root

    # -- terminal exits ------------------------------------------------------

    def _exit_questions(self, entries: list[dict], round_: int,
                        initial: bool) -> None:
        pass_ = "pass" if initial else "fix pass"
        self._exit_with_document(
            "plan-questions", "the plan-writer's questions", entries,
            [f"The plan-writer's {pass_} r{round_} on slice "
             f"{self.slice_num}'s plan stopped on what only you can rule. "
             "Your answers go into plan.md's rulings section in your words, "
             "and the plan loop resumes the pass with them."],
            "questions", f"QUESTIONS PENDING (plan-writer r{round_})")

    def _exit_adjudication(self, entries: list[dict], round_: int) -> None:
        """The review's document opens on its first ask: no context."""
        self._exit_with_document(
            "plan-review", "the plan review's findings", entries, [],
            "review", f"REVIEW PENDING RULINGS (plan-reviewer r{round_})")

    def _exit_with_document(self, slug: str, what: str, entries: list[dict],
                            context: list[str], reason: str,
                            headline: str) -> None:
        """Exit 4 with the asks as a document in the slice's asks/, for the
        session to register with Pilot (docs/pilot.md § The documents): its
        path on stdout and in the exit record. Nothing is committed — the
        session commits what it registers. A document that cannot be written
        is logged, and the exit stands without it."""
        document = None
        try:
            document = str(render_asks_document(
                self.slice_dir, slug, f"Slice {self.slice_num}: {what}",
                self.state.get("step"),
                # A document of one ask carries no summary (document-format).
                (f"Slice {self.slice_num}'s plan waits on {len(entries)} "
                 "rulings before the plan loop can go on"
                 if len(entries) > 1 else None),
                context, entries))
        except (asks_checks.AskError, OSError) as e:
            self.log(f"{headline}: the document was not written: {e}")
        self._exit_facts = {"reason": reason, "document": document}
        self.log(f"{headline} — {document or 'no document'}")
        if document:
            print(f"document: {document}", flush=True)
        print(f"{headline} — register the document; its answers go into "
              "plan.md's rulings section, then rerun.", file=sys.stderr)
        sys.exit(4)

    def _bail(self, bail: Bailout) -> None:
        self._exit_facts = {"reason": bail.reason}
        # The pass the rerun starts follows this stop.
        self._why_next("Resumed after the loop stopped: "
                       + bail.reason.replace("_", " "))
        payload = {"reason": bail.reason, "details": bail.details,
                   "ts": loop_basics._now_iso()}
        with open(self.slice_dir / "plan_bailout.json", "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        self.log(f"BAIL-OUT ({bail.reason}): {bail.details[:300]}")
        print(f"BAIL-OUT ({bail.reason}) — see "
              f"{self.slice_dir / 'plan_bailout.json'}", file=sys.stderr)
        sys.exit(3)

    # -- top level -----------------------------------------------------------

    def _assert_agents(self) -> None:
        """kc's --agent does not validate names; assert the two roles resolve
        before dispatching anything."""
        missing = [role for role in ("plan-writer", "plan-reviewer")
                   if not (kc_session.AGENTS_DIR / f"{role}.md").is_file()]
        if missing:
            print("Error: agent definition(s) not found: "
                  + ", ".join(missing)
                  + f" (searched {kc_session.AGENTS_DIR}) — reinstall the dev plugin",
                  file=sys.stderr)
            sys.exit(2)

    def _has_phases(self) -> bool:
        """A plan that already parses with phases (a reset re-plan) enters at
        review; a seeded header-only plan enters at writing."""
        try:
            phases, errors = parse_plan(self.plan_path.read_text())
        except OSError:
            return False
        return bool(phases) and not errors

    def _init_state(self) -> None:
        # The old loop's last sign of life, before this one writes a line.
        last_seen = self._log_last_written()
        self.state = _read_json(self.state_path) or {}
        if self.state and self.state.get("exit") is None \
                and isinstance(self.state.get("progress"), list):
            self.state["progress"] = self._bank_killed(self.state["progress"],
                                                       last_seen)
        if not self.state:
            self.state = {
                "slice": self.slice_name,
                "created_at": loop_basics._now_iso(),
                "plugin_version": plugin_version(),
                "orchestrator": _orchestrator_record(),
                "phase": "reviewing" if self._has_phases() else "writing",
                "base": None,
                "writer_rounds": 0,
                "review_rounds": 0,
                "pending_review": None,
                "pending_questions": None,
                "history": [],
            }
        # Kept as it is on a rerun; seeded once, saved below before the
        # start is reported, so the first `wait` finds it.
        if "progress" not in self.state:
            self.state["progress"] = self._seed_progress()
        # This run's driver, over whichever run recorded itself last; the
        # last run's exit cleared, so a `wait` under this run never reads it
        # as this one's end; the plan task kept for the reruns without one.
        self.state["driver"] = dict(self._plan_lock.driver)
        self.state.pop("exit", None)
        if self.step:
            self.state["step"] = self.step
        self._owns_state = True
        self._save_state()

    @staticmethod
    def _bank_killed(steps: list[dict], last_seen: str | None) -> list[dict]:
        """A rerun's list where the loop before it was killed, no exit on
        record: the open stretch its step's clock was left with banked up to
        `last_seen`, that loop's last sign of life, so the time it stood dead
        is not the step's; dropped with no log to tell it. A clean exit
        banked it already. The step stays active, its clock stopped: the
        rerun's next pass finishes it, as after any exit."""
        if last_seen is not None:
            return pilot_steps.bank(steps, last_seen)
        for step in [s for s in steps if isinstance(s, dict)
                     and s.get("state") == pilot_steps.ACTIVE
                     and not s.get("paused") and s.get("started")]:
            steps = pilot_steps.bank(steps, step["started"], step["code"])
        return steps

    def _ensure_report(self) -> None:
        """The slice's close-out report exists before the first dispatch —
        its store created and committed by the loop (by name; the spec repo
        is a shared tree). A rerun finds the store and leaves it be. Runs
        under the bail handler: a git or store failure is a bail
        (plan_bailout.json), never a traceback. This is where the loop
        records its base branch — before the store is written, so a report
        created onto the wrong branch and bailed on cannot be found (and
        skipped) by the rerun."""
        self._assert_on_base()
        store = store_path(self.slice_dir)
        try:
            created = init_report(self.slice_dir)
        except ReportError as e:
            raise Bailout("protocol_failure", details=str(e)) from None
        if created:
            self.git("add", str(store))
            self.git("commit", "-m",
                     f"slice {self.slice_num}: close-out report")
            self.log(f"created {store.name}")
            self._push_spec()

    # -- the exit-0 seed: the actions the plan already owes ---------------------

    def _held_repo_name(self, target: str) -> str:
        """The held repo's directory name as the run loop's push check names
        it: that of `_held_root`. The seeded headline is then the one that
        check would write, so it finds this entry instead of adding its own."""
        root = self._held_root(target)
        return target if root is None else root.name

    def _held_root(self, target: str) -> Path | None:
        """Where the held repo is, as the run loop has it
        (`_resolve_target(target).git_root`): a sibling path, resolved against
        the code repo; a GitHub target's clone (the path alone — nothing is
        cloned here), None for one that does not read; a component's, the code
        repo."""
        if github_target.is_github(target):
            try:
                return github_target.clone_path(target)
            except ValueError:
                return None
        if target.startswith("/"):
            return Path(target)
        if target.startswith("../"):
            return (self.repo_root / target).resolve()
        return self.repo_root

    def _criteria(self) -> list[dict]:
        """verification.json's items, as far as they read — the seed is a
        convenience at exit 0, not a second check of the file."""
        try:
            items = json.loads(
                (self.slice_dir / "verification.json").read_text()
            ).get("items", [])
        except (OSError, ValueError, AttributeError):
            return []
        if not isinstance(items, list):
            return []
        return [item for item in items if isinstance(item, dict)]

    def _owed_actions(self) -> list[dict]:
        """The actions the plan owes the operator, as it stands at exit 0,
        each as `seed_action` takes it: one per repo `## Push holds` holds,
        with the criteria verification.json marks `owed_after` that push; one
        per other act a criterion is `owed_after`, with every criterion that
        shares it."""
        try:
            holds, errors = parse_push_holds(self.plan_path.read_text())
        except OSError:
            holds, errors = [], []
        for error in errors:
            self.log(f"push holds: {error} — not seeded")
        groups = owed_groups(self._criteria())
        pushes: dict[str, list[tuple[str, str]]] = {}
        for target, why in holds:
            pushes.setdefault(self._held_repo_name(target), []).append(
                (target, why))
        held = {_target_key(target) for target, _ in holds}
        return [
            *(self._push_action(name, of, [
                item for target, _ in of
                for item in groups.get(_target_key(target), [])])
              for name, of in pushes.items()),
            *(self._act_action(group) for after, group in groups.items()
              if after not in held)]

    def _push_action(self, name: str, holds: list[tuple[str, str]],
                     owed: list[dict]) -> dict:
        """The action of a held repo: the push is the act, and its headline
        the one the run loop's push check looks for. Its last paragraph is on
        the project's checks, which that one brings up to date (by_hand.py)."""
        def row(item: dict) -> str:
            desc = " ".join(_owed_text(item, "description").split())
            short = textwrap.shorten(desc, SEED_CRITERION_WIDTH,
                                     placeholder=" …")
            return f"- {item.get('id') or '?'}" + (f" — {short}" if desc else "")

        body = [f"`plan.md`'s `## Push holds` section holds `{target}`: {why}"
                for target, why in holds]
        consequence = f"until you push it, nothing {name} deploys carries the slice"
        provenance = "read — `plan.md`'s `## Push holds`"
        proposal = "Push it when the hold lifts."
        if owed:
            ids = ", ".join(_ids(owed))
            body += [*_owed_words(owed),
                     "Criteria owed after that push — the run cannot prove "
                     "them, so they stay open until the push lands and are "
                     "settled after it:",
                     "\n".join(row(item) for item in owed)]
            consequence += (f", and {ids} "
                            + ("stays" if len(owed) == 1 else "stay")
                            + " unproven")
            provenance += " and `verification.json`'s `owed_after`"
            proposal = _owed_proposal(
                owed, "Push it when the hold lifts, then say so: the session "
                      f"settles {ids} after the push.", proposal)
        root = self._held_root(holds[0][0])
        if root is not None and (
                said := by_hand.at_planning(self.repo_root, root)):
            body.append(said)
        return {"headline": f"Push {name} by hand when its hold lifts",
                "body": "\n\n".join(body), "consequence": consequence + ".",
                "provenance": f"{provenance}, {SEEDED}", "proposal": proposal,
                "settles": _ids(owed), "push": True}

    @staticmethod
    def _act_action(owed: list[dict]) -> dict:
        """The action of any other act, for the criteria that share it: its
        headline the `owed_act`, whole, its body the `owed_how` and what has
        to hold once it is done. Criteria that word no act, as those of a plan
        completed before 0.10.178, are headed by their `owed_after`."""
        ids = ", ".join(_ids(owed))
        after = " ".join(_owed_text(owed[0], "owed_after").split())
        one = len(owed) == 1
        act = next((" ".join(text.split()) for item in owed
                    if (text := _owed_text(item, "owed_act"))), "")
        words = _owed_words(owed, act)
        if not act:
            words.append(f"`verification.json` marks {ids} owed after: {after}. "
                         "The run cannot take that action; settle "
                         f"{'the criterion' if one else 'the criteria'} once "
                         "it has happened.")
        rows = [f"- {item.get('id') or '?'} — "
                + " ".join(_owed_text(item, "description").split())
                for item in owed if _owed_text(item, "description")]
        if rows:
            words.append("What has to hold once it is done:\n\n" + "\n".join(rows))
        return {
            "headline": act or f"Settle {ids} after {after}",
            "body": "\n\n".join(words),
            "consequence": f"{ids} {'stays' if one else 'stay'} unproven until "
                           "then; acceptance does not settle "
                           f"{'it' if one else 'them'}.",
            "provenance": f"read — `verification.json`'s `owed_after`, {SEEDED}",
            "proposal": _owed_proposal(
                owed, "When that has happened, say so: the session settles "
                      f"{ids} in verification.json."),
            "settles": _ids(owed)}

    def _seed_outstanding(self) -> None:
        """At exit 0, enter the actions the plan already owes into the
        close-out report, so the operator's runbook does not hang on
        a later role noticing them. One the report already holds is not
        entered again (`seed_action`): the loop reruns after questions and
        adjudication, and a slice may be replanned. What changed is committed
        under the same branch check as `_ensure_report`; a report that
        refuses an entry is logged, never a failed plan."""
        actions = self._owed_actions()
        if not actions:
            return
        self._assert_on_base()
        seeded = 0
        for action in actions:
            headline = action["headline"]
            try:
                eid, did = seed_action(self.slice_dir, **action)
            except ReportError as e:
                self.log(f"close-out entry not written ({e}): {headline}")
                continue
            if did == "held":
                self.log(f"close-out {eid} already holds: {headline}")
                continue
            seeded += 1
            self.log(f"close-out {eid}: {headline}"
                     + (" (the plan changed)" if did == "amended" else ""))
        if seeded:
            self.git("add", str(store_path(self.slice_dir)))
            self.git("commit", "-m",
                     f"slice {self.slice_num}: seed close-out "
                     "outstanding actions")
            self._push_spec()

    def _take_plan_lock(self) -> None:
        """One plan loop on a slice, and none beside a live run of it —
        refused (exit 2) before the loop reads or writes anything, so a
        second loop is told about the first rather than about the first's
        uncommitted plan.md. The run loop's lock is only probed, never
        taken or created: the run is not this loop's to hold off."""
        holder = self._plan_lock.acquire()
        if holder is not None:
            print(f"Error: {self._plan_lock.lock_path} is held — another plan "
                  "loop is running this slice:\n"
                  + "\n".join(f"  {line}" for line in holder.splitlines())
                  + "\nTwo plan loops edit one plan.md and interleave one "
                    "plan_log.txt. `ps` sees only this pod's processes, so the "
                    "holder may be alive in another environment: wait for it, "
                    "or stop it in the environment its note names.",
                  file=sys.stderr)
            sys.exit(2)
        run_lock = self.slice_dir / "run.lock"
        if loop_locks.lock_held(run_lock):
            self._plan_lock.release()
            note = holder_note(run_lock) or "(no holder note)"
            print(f"Error: {run_lock} is held — a run loop is running this "
                  "slice:\n"
                  + "\n".join(f"  {line}" for line in note.splitlines())
                  + "\nRe-planning under a live run rewrites the queue it is "
                    "executing. Wait for the run to end, or stop it in the "
                    "environment its note names.",
                  file=sys.stderr)
            sys.exit(2)

    def run(self) -> None:
        if not (self.slice_dir / "slice.md").exists():
            print(f"Error: {self.slice_dir} has no slice.md", file=sys.stderr)
            sys.exit(2)
        if not self.plan_path.exists():
            print(f"Error: {self.plan_path} does not exist — the plan-slice "
                  "stage seeds it (requirements/rulings) before the loop "
                  "runs.", file=sys.stderr)
            sys.exit(2)
        self._take_plan_lock()
        # Let go at every exit — sys.exit's included, which passes through —
        # and the exit recorded before the lock goes, so a `wait` that sees
        # the lock free finds it.
        try:
            self._run()
        except BaseException as e:
            self._record_exit(_exit_status(e))
            raise
        finally:
            self._plan_lock.release()

    def _run(self) -> None:
        # Before anything is read or written: a halt at the start runs
        # nothing, and the start after it is the same command again.
        if loop_halts.halt_requested():
            print(f"Halted: {loop_halts.HALT_FILE} is present — Pilot's halt "
                  "holds, and the plan loop does not start. Rerun once the "
                  "file is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
        self._assert_agents()
        dirty = self._slice_dirty_paths()
        # What a pass left there when a usage limit ended its session
        # (`_leave_the_pass`) is the pass's own, which runs again now.
        exit_ = (_read_json(self.state_path) or {}).get("exit") or {}
        dirty = [path for path in dirty if path not in (exit_.get("left") or ())]
        if dirty:
            print(f"Error: uncommitted changes under {self.slice_dir}; "
                  "commit (stage by name) before running the loop:",
                  file=sys.stderr)
            for path in dirty:
                print(f"  {path}", file=sys.stderr)
            sys.exit(2)
        self._init_state()
        self._keep_start_facts()
        (self.slice_dir / "plan_bailout.json").unlink(missing_ok=True)
        # The start point: every refusal is behind it, and plan_state.json
        # is on disk for the `wait` that follows a detached start at once.
        if self.on_start is not None:
            self.on_start()

        # A questions exit resumes into the pass that raised (or must absorb)
        # the questions, now answered in plan.md's rulings section. A review
        # exit resumes into the one fix pass, always: nothing of the plan
        # says whether the rulings' fixes are in it — recording the rulings
        # is required either way, and ordering/not-in-scope maintenance
        # follows from a reversed ruling — so inferring it silently shipped
        # unfixed plans, and nobody reads the plan after the loop to catch it.
        if self.state["phase"] == "questions":
            self.state["phase"] = ("fixing" if self.state["pending_review"]
                                   else "writing")
            self._save_state()
        elif self.state["phase"] == "adjudicating":
            self.log("dispatching the writer fix pass for the ruled review")
            self.state["phase"] = "fixing"
            self._save_state()

        try:
            self._assert_current()
            self._ensure_report()
            while True:
                phase = self.state["phase"]
                rounds = {key: self.state[key]
                          for key in ("writer_rounds", "review_rounds")}
                # Pilot's halt, between passes — the safe point: the
                # pass in flight finishes, and the rerun takes the next
                # one from `phase`, its round not yet drawn.
                if phase in HALT_PASSES and loop_halts.halt_requested():
                    raise Halted(f"before the {HALT_PASSES[phase]}")
                if phase == "writing":
                    self._writer_pass(initial=True)
                elif phase == "fixing":
                    self._writer_pass(initial=False)
                elif phase == "reviewing":
                    self._review_round()
                elif phase == "done":
                    # A sibling's ruling once the review is behind the plan:
                    # one more writer pass takes it in, unreviewed, as the
                    # fix pass after a ruled review is, and back to done —
                    # folding again only a file that arrived since.
                    row = self._fold_incoming("exit")
                    if row is None:
                        break
                    self.log("[rulings] folded after the review — one more "
                             "plan-writer fix pass takes them in, unreviewed")
                    self._why_next(
                        f"Follows {rulings_said(row['rulings'], row['from'])}"
                        ", folded in after the review")
                    self.state.update(phase="fixing", fold_pass=True)
                    self._save_state()
                else:
                    raise Bailout("protocol_failure",
                                  details=f"unknown phase {phase!r}")
            self._assert_current(plugin=False)
            self._verify_review_on_file()
            self._verify_plan_parses()
            self._seed_outstanding()
            self._keep_plan_size()
        except Bailout as bail:
            self._bail(bail)
        except KeyboardInterrupt:
            self.log("interrupted — plan_state.json is current; rerun to "
                     "continue")
            print("Interrupted — rerun to continue.", file=sys.stderr)
            sys.exit(130)
        except Halted as halt:
            self._exit_facts = {
                "halted": loop_halts.halted_said(loop_halts.halt_facts(halt))}
            if isinstance(halt, loop_halts.UsageLimitHalt):
                self._leave_the_pass(phase, rounds)
            cause, lifts = loop_halts.halt_cause(halt)
            self.log(f"HALTED {halt.where}: {cause} — plan_state.json is "
                     f"current; rerun {lifts}")
            print(f"Halted {halt.where}: {cause} — rerun {lifts}.",
                  file=sys.stderr)
            sys.exit(EXIT_HALTED)

        at = loop_basics._now_iso()
        self._progress(lambda steps: pilot_steps.finish_active(steps, at))
        self.log(f"plan complete: {self.state['writer_rounds']} writer "
                 f"pass(es), review on file")
        self.announce(f"plan complete: {self.state['writer_rounds']} writer "
                      f"pass(es), review on file")
        sys.exit(0)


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


def launch_steps(before, after) -> list[dict] | None:
    """The list a launch publishes before it hands back (AIWF-200), so that
    a step the loop starts after it stood on the work item's first list:
    a rerun's, from `before`, the state read before the loop was spawned,
    as it stood then — done steps done, a step left active by the stop
    still active, the rest pending; a fresh launch's, from `after`, the
    state the loop seeded, every step not done pending
    (pilot_steps.pending_first), whatever the loop has started since —
    the grounding, done before the loop, stays done. None with no list."""
    held = before.get("progress") if isinstance(before, dict) else None
    if isinstance(held, list) and held:
        return [dict(s) for s in held if isinstance(s, dict)]
    seeded = after.get("progress") if isinstance(after, dict) else None
    if not isinstance(seeded, list) or not seeded:
        return None
    return [dict(s) if s.get("state") == pilot_steps.DONE
            else pilot_steps.pending_first([s])[0]
            for s in seeded if isinstance(s, dict)]


def publish_launch(state_path: Path, log_path: Path, before) -> None:
    """A launch's first publication (`launch_steps`), from the launcher — a
    process of the session's own, with its live Pilot credentials — once
    the loop has started and before the lines hand it back. Best-effort as
    every publication is: no list sends nothing, a send that fails is a
    `[launch]` line in plan_log.txt, and nothing fails the launch."""
    steps = launch_steps(before, _read_json(state_path))
    if steps:
        pilot_progress.publish_steps(
            steps, lambda text: _append_wait_line(log_path, text, "launch"),
            loop=pilot_steps.PLAN)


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


def ground_clock(slice_dir: Path, state: str, log_line,
                 now: str | None = None) -> int | None:
    """The grounding's clock, kept in the slice's run records
    (GROUND_CLOCK) between the session's `progress` calls: `pending` clears
    a start an earlier grounding left, `active` notes its start, `done`
    answers the whole seconds from that start and clears it. None for a
    `done` with no start known — no `active` before it, or no run records
    to keep one — and for the other two. Bookkeeping: a file that cannot
    be read or written is no start, and a write that fails is one line
    through `log_line`."""
    folder = run_records_dir(slice_dir)
    if folder is None:
        return None
    path = folder / GROUND_CLOCK
    now = now or loop_basics._now_iso()
    if state == pilot_steps.ACTIVE:
        RunRecords(folder, log_line).write(GROUND_CLOCK, {"started": now})
        return None
    held = _read_json(path) if state == pilot_steps.DONE else None
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
    started = held.get("started") if isinstance(held, dict) else None
    try:
        seconds = (datetime.fromisoformat(now)
                   - datetime.fromisoformat(started)).total_seconds()
    except (TypeError, ValueError):
        return None
    return min(max(int(seconds), 0), pilot_steps.DURATION_MAX)


def publish_grounding(slice_dir: Path, state: str, log_line) -> None:
    """One publication of the grounding steps: the grounding in `state`,
    the writer's pass and the review pending, each with its kind in the
    plan, sent to Pilot from this process's own environment
    (pilot_progress.publish_steps). `done` carries the grounding's duration
    from its start (`ground_clock`), and none where no start is known. The
    grounding names no conversation: the preparer runs in the stage's own
    session."""
    plan = pilot_steps.PLAN
    ground = pilot_steps.make_step("ground", STEP_LABELS["ground"],
                                   state, loop=plan)
    duration = ground_clock(slice_dir, state, log_line)
    if duration is not None:
        ground["duration"] = duration
    steps = [ground,
             pilot_steps.make_step("write", STEP_LABELS["write"], loop=plan),
             pilot_steps.make_step("review", STEP_LABELS["review"],
                                   loop=plan)]
    pilot_progress.publish_steps(steps, log_line, loop=plan)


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
