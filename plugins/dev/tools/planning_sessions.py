#!/usr/bin/env python3
"""A session of the plan loop's: the guards before it, its dispatch under the role's model and
timeout, its verdict, one nudge where the verdict or a commit is missing, and its history row.

The loop never resumes an agent session but to nudge it: every pass is a fresh context reading its
inputs from the slice folder (slice.md, plan.md, the review). kc_session.run_kc_session is the one
kc dispatch helper, the run loop's too.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import sys
import time
from pathlib import Path

import kc_session
import loop_basics
import loop_errors
import loop_halts
import spec_repo_push
from kc_session import SPAWN_ENV, _transcript_path, spawn_flags
from loop_basics import _read_json
from planning_basics import MODELS, NUDGE_TIMEOUT, TIMEOUTS, VERDICTS, Bailout
from planning_prompts import COMMIT_NUDGE_PROMPT, VERDICT_NUDGE_PROMPT
from plugin_install import assert_plugin_current
from role_verdicts import _protocol_failure_detail, assert_verification_keys


class PlanningSessions:
    """`PlanLoop`'s sessions."""

    def _assert_current(self, plugin: bool = True,
                        in_flight: bool = False) -> None:
        """The run loop's guards, in this loop's bail vocabulary: the
        installed plugin — the one the agent about to run loads — is this
        loop's, and verification.json holds no key this loop would ignore.
        Before the run, before every dispatch, and (keys only) before the
        exit-0 seed reads the file. A newer plugin is gone on from
        (newer_plugin.py), but for a nudge, whose pass is `in_flight`."""
        try:
            if plugin:
                said = assert_plugin_current(
                    "plan_loop.py",
                    " (a plan loop rerun resumes from plan_state.json on its "
                    "own)", in_flight)
                if said and not self._checkout_logged:
                    self._checkout_logged = True
                    self.log(f"[plugin] {said}")
            assert_verification_keys(self.slice_dir)
        except loop_errors.Bailout as e:
            raise Bailout(e.reason, details=e.details) from None

    def _nudge(self, prompt: str, session_id: str, label: str,
               role: str) -> None:
        """One resume of the session; the nudge over, the spec repo is
        pushed (`_push_spec`) — what the nudged session committed there, a
        hand-back fixed, goes out with it."""
        self.log(f"{label} nudging the session (resume)")
        with spec_repo_push.pushing_after(self._push_spec):
            try:
                self._assert_current(in_flight=True)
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
