#!/usr/bin/env python3
"""The fixes pass, `run_loop.py fixes`, from its refusals to its end: the exits it can take, its
record and its step, and a stopped one taken up again or started over.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import delivery_commands
import fixes_delivery
import fixes_shared
import kc_environment
import loop_basics
import loop_halts
import newer_plugin
import pilot_steps
import push_ask
import put_aside
import run_questions
import take_back
from close_out_fixes import fixes_worklist
from close_out_store import ReportError, store_path
from detached_run import _exit_status, fixes_lines
from driver_config import BAIL_DETAILS_CAP
from loop_basics import _clip, _read_json
from loop_errors import Bailout, FixesLeftOut, FixesSetupFailed, Halted, NewerPlugin
from loop_halts import EXIT_HALTED, halt_cause, halt_facts, halt_requested
from step_lists import (
    CLOSE_OUT_STEP,
    CLOSE_OUT_STEPS,
    FIXES_LABEL,
    FIXES_PAUSE,
    FIXES_STEP,
    fixes_ended,
    fixes_unrun,
    take_close_out_steps,
)


class RunFixes:
    """The fixes pass as `RunLoop` runs it."""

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
        with newer_plugin.goes_on(self, "fixes"):
            self._fixes_held()

    def _fixes_held(self) -> None:
        """The pass under run.lock, and its exit on record."""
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
            self._assert_current(plugin=False)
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
                # Not among the refusals above: the newer plugin's driver goes
                # on with a pass that has started. One that was over is none
                # to go on with, and the next driver would begin it again.
                self._assert_current()
                self._fixes_pass()
        except NewerPlugin as newer:
            self.devlock.release(self.log)
            self._leave_to(newer)
            raise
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
        delivery_commands.end_left(self)     # before the installs, as at a run's start
        fx = self.state.get("fixes")
        stage = fx.get("stage") if isinstance(fx, dict) else None
        # `landing` is the delivery of a pass an older plugin stopped in
        if stage in ("landing", fixes_delivery.STAGE, "record"):
            fx["stage"] = ("record" if stage == "record"
                           else fixes_delivery.STAGE)
            self.log(f"[fixes] the pass is taken up at its {fx['stage']}")
            fixes_shared.of_an_older_plugin(self, fx)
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
