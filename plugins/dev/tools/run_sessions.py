#!/usr/bin/env python3
"""The sessions of a run's roles: what is checked and committed before each, its round up to
a verdict that can be ruled on, the nudges to one that ended short, the waits at a usage limit
and at Pilot's halt, and the history row that a round leaves. kc's part of a session is in
kc_session.py, and a round that a stop cut short in run_reattach.py.

Every session ends by writing the verdict file that its dispatch names, and leaves the
worktree committed. One that misses either gets one nudge; after it a missing verdict counts
as `blocked`, and an uncommitted tree bails. A session that the account's session limit killed
has no outcome: the driver waits for the reset and dispatches the same round again.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import debrief
import kc_session
import loop_basics
import pilot_steps
import put_aside
from close_out_store import store_path
from driver_config import LOST_WAIT_CAP, MODELS, NUDGE_TIMEOUT, TIMEOUTS
from kc_session import SPAWN_ENV, _transcript_path, spawn_flags, swallowed_nudge
from loop_basics import _read_json
from loop_errors import Bailout, Halted
from loop_halts import (
    HALT_POLL,
    SESSION_LIMIT_FALLBACK,
    SESSION_LIMIT_GRACE,
    SESSION_LIMIT_MAX_SLEEP,
    UsageLimitHalt,
    halt_requested,
    parse_session_limit_reset,
    session_limit_notice,
    usage_limit_notice,
)
from plugin_install import assert_plugin_current
from role_verdicts import (
    VERDICTS,
    _protocol_failure_detail,
    _verdict_valid,
    assert_verification_keys,
)
from run_prompts import COMMIT_NUDGE_PROMPT, LOST_WAIT_PROMPT, VERDICT_NUDGE_PROMPT
from spec_repo_push import pushing_after
from step_lists import USAGE_HALT


class Round(NamedTuple):
    """A round as it was dispatched (`_dispatch_rounds`), the same for each of
    its sessions. `round_` is its number, `shown` its role as an announcement
    names it, and `label` what its log lines open with."""
    role: str
    cwd: Path
    verdict_path: Path
    phase_id: str | None
    round_: int
    agent: str | None
    shown: str
    label: str

    @property
    def name(self) -> str:
        """Its phase, where it has one, and its role."""
        return (f"P{self.phase_id} " if self.phase_id else "") + self.shown


class RunSessions:
    """`RunLoop`'s dispatches."""

    def _assert_current(self, plugin: bool = True,
                        in_flight: bool = False) -> None:
        """Before the run and before every dispatch: the installed plugin —
        the one the agent about to run loads — is this loop's, and
        verification.json holds no key this loop would ignore. Each can change
        under a running loop (a marketplace update, a newer agent). A newer
        plugin is gone on from (newer_plugin.py), but for a dispatch to a
        session of a round that is `in_flight`. `plugin` off, the keys
        alone."""
        if plugin:
            said = assert_plugin_current(
                "run_loop.py", " plus --resume (a run loop resumes from "
                "state.json)", in_flight)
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
                self._assert_current(in_flight=True)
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
        (`_spawn_executor`), `cycle` a slice review's round over the work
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
        rd = Round(role, cwd, verdict_path, phase_id, round_, agent, shown,
                   label)

        nudged = False
        recoveries = 0
        carried_s = 0        # the round's seconds before a recovery resume
        while True:
            self._open_session(rd, facts, resume_session)
            t0 = time.monotonic()
            try:
                returncode, result = self._run_session(rd, prompt,
                                                       resume_session)
            except subprocess.TimeoutExpired:
                verdict, stuck = self._salvage_timeout(rd, carried_s)
                duration_s = TIMEOUTS[role]
                session_id = stuck or resume_session
                returncode = 0
                break
            duration_s = int(time.monotonic() - t0)

            session_id = result.session_id
            verdict = _read_json(verdict_path)
            if _verdict_valid(role, verdict):
                break
            if self._waited_for_limit(rd, result, duration_s, facts):
                # the redispatch is a row of its own, begun when it starts
                facts = dict(facts, started_at=None)
                continue
            if not session_id:
                break

            recovery = self._ask_for_verdict(rd, session_id, recoveries)
            if recovery is not None:
                recoveries += 1
                carried_s += duration_s
                prompt, resume_session = recovery, session_id
                continue
            nudged = True
            verdict = _read_json(verdict_path)
            if _verdict_valid(role, verdict):
                returncode = 0  # the nudge completed the protocol
            break

        # The round's duration covers its recovery resumes too.
        return (returncode, verdict, session_id, duration_s + carried_s,
                nudged, recoveries, facts)

    def _open_session(self, rd: Round, facts: dict,
                      resume_session: str | None) -> None:
        """What comes before a session of the round `rd`: no verdict on disk
        but the one it is to write, the in-flight record, Pilot's halt, and
        the narration."""
        rd.verdict_path.unlink(missing_ok=True)
        facts["started_at"] = facts["started_at"] or loop_basics._now_iso()
        self.state["in_flight"] = {
            "phase": rd.phase_id, "role": rd.role, "round": rd.round_,
            "verdict_path": str(rd.verdict_path), "session": resume_session,
            "plan": [p.id for p in self._plan_phases()], **facts,
            **({"behind": self._reattach} if self._reattach else {}),
        }
        self._save_state()
        # Pilot's halt stops the round before its session, with the
        # in-flight record already on disk: the resume dispatches the
        # round under the number it banked, as after an interrupt here.
        self._halt_point(f"before the {rd.label} session")

        self.log(f"{rd.label} session starting"
                 + (" (resume)" if resume_session else ""))
        self.announce(rd.name
                      + (f" r{rd.round_}" if rd.round_ else "")
                      + (" (resume)" if resume_session else ""))

    def _run_session(self, rd: Round, prompt: str,
                     resume_session: str | None) -> tuple:
        """One session of the round `rd`, fresh or resumed, with the checks
        and the commit every dispatch opens with; `run_kc_session`'s answer.
        Its id goes on the in-flight record as soon as it is known."""
        def _note_session(sid: str) -> None:
            self.log(f"{rd.label} session {sid} — transcript "
                     f"{_transcript_path(rd.cwd, sid)}")
            changed = self._add_conversation(sid)
            in_flight = self.state.get("in_flight")
            if in_flight and in_flight.get("session") != sid:
                in_flight["session"] = sid
                changed = True
            if changed:
                self._save_state()

        model, effort = MODELS[rd.role]
        self._assert_spec_on_base()
        self._assert_current(in_flight=resume_session is not None)
        self._commit_own_entries(rd.name)
        return kc_session.run_kc_session(
            prompt=prompt,
            cwd=str(rd.cwd),
            timeout=TIMEOUTS[rd.role],
            agent=rd.agent,
            model=model,
            effort=effort,
            resume_session=resume_session,
            extra_env=SPAWN_ENV,
            flags=spawn_flags(rd.role, self.log),
            progress=lambda line: self._emit(f"    {rd.label} {line}"),
            on_session=_note_session,
        )

    def _salvage_timeout(self, rd: Round,
                         carried_s: int) -> tuple[dict, str | None]:
        """The verdict of the round `rd`'s session whose timeout is being
        handled, and the session's id; the bail where it left no verdict.
        `carried_s` is what the round's sessions before it took."""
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
        verdict = _read_json(rd.verdict_path)
        timeout = TIMEOUTS[rd.role]
        if not _verdict_valid(rd.role, verdict):
            self._debrief(rd.role, rd.phase_id, rd.round_,
                          timeout + carried_s, verdict)
            raise Bailout(
                "timeout", phase=rd.phase_id,
                details=f"{rd.role} exceeded {timeout}s",
            ) from None
        self.log(f"{rd.label} timed out after {timeout}s, but had "
                 f"already written {rd.verdict_path.name} — salvaged")
        return verdict, stuck

    def _waited_for_limit(self, rd: Round, result, duration_s: int,
                          facts: dict) -> bool:
        """Whether a session of the round `rd` that left no verdict ended at
        the account's session limit, which is then waited out: the same round
        is dispatched again. Any other limit halts the run."""
        notice = session_limit_notice(result)
        if notice is not None:
            # The account's window, not this agent's failure: record it,
            # wait it out, and dispatch the same round again.
            self.state["in_flight"] = self._reattach
            self._record(rd.phase_id, rd.role, rd.round_, "session_limit",
                         notice.replace("\n", " ")[:200], result.session_id,
                         duration_s,
                         transcript=_transcript_path(rd.cwd,
                                                     result.session_id),
                         dispatch=facts)
            self._wait_out_session_limit(notice, rd.label)
            return True
        limit = usage_limit_notice(result)
        if limit is not None:
            # Any other limit can hold for days: the run halts, and the
            # in-flight record stays as an interrupt leaves it, so the
            # resume takes the same round up under the number it banked,
            # in the session it was in where its role reattaches.
            raise UsageLimitHalt(f"in the {rd.label} session", limit)
        return False

    def _ask_for_verdict(self, rd: Round, session_id: str,
                         recoveries: int) -> str | None:
        """The nudge to a session of the round `rd` that ended without a
        verdict. None once it has been asked; the recovery prompt where the
        session is to be resumed instead, `recoveries` times resumed before.

        One nudge — but a nudge the harness swallows for its stopped-task
        bookkeeping is a session cut mid-wait (a sub-agent's or a backgrounded
        command's report died with the process), not one that forgot its
        verdict, and the verdict nudge's "do not start new work" leaves it no
        legal move. Such a session is resumed with the recovery prompt under
        the role's own timeout, so it can recover the lost report and finish;
        past LOST_WAIT_CAP the nudge falls back to its same-prompt retry."""
        outcomes = (f"; outcome must be one of {sorted(VERDICTS[rd.role])}"
                    if rd.role in VERDICTS else "")
        swallowed = self._nudge(
            VERDICT_NUDGE_PROMPT.format(verdict_path=rd.verdict_path,
                                        outcomes=outcomes),
            rd.cwd, session_id, rd.label, rd.role,
            retry=recoveries >= LOST_WAIT_CAP)
        if not swallowed or recoveries >= LOST_WAIT_CAP:
            return None
        self.log(f"{rd.label} nudge swallowed by the harness's "
                 f"stopped-task recovery — the session was cut "
                 f"mid-wait; resuming it to recover the lost report "
                 f"and finish ({recoveries + 1}/{LOST_WAIT_CAP})")
        return LOST_WAIT_PROMPT.format(verdict_path=rd.verdict_path,
                                       outcomes=outcomes)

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
        dispatch, every iteration of the phase loop, every full test run and
        each of its commands, every push, every check before one and every take
        of origin passes one, and so does each look at a command that follows a
        build; the devlock wait and the session-limit sleep look for the file as
        they poll."""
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
