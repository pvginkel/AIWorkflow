#!/usr/bin/env python3
"""The course of a planning, from the lock it takes to its end: what a start is refused for, then
pass after pass by the state's `phase`, and the gate and the seed before exit 0. A bail ends here
too.

One loop plans a slice at a time: it holds <slice>/plan.lock for the run, the lock's note naming
its KubeCoder environment, host and pid with a heartbeat (loop_locks.SliceLock), and
plan_state.json's `driver` recording the same for `status`. A second plan loop, or one started
while the slice's run loop holds run.lock, is refused with exit 2, naming the holder.

The loop is the first to run on a slice, so it creates and commits the slice's close-out report
(<slice>/close-out.json, the store; the close-out.md and close-out-record.md rendered from it are
docs/close-out.md's) before its first dispatch.

Pilot's halt file (loop_halts.HALT_FILE) is looked for before every pass: present, the loop exits 7
with plan_state.json current, and the rerun once it is gone takes the next pass; present at the
start, nothing runs. A pass whose session the account's usage limit ended exits 7 too, the reset in
the exit's record, and the rerun runs it again under its round.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import sys

import loop_basics
import loop_halts
import loop_locks
import newer_plugin
import pilot_steps
from close_out_store import ReportError, init_report, store_path
from detached_run import _exit_status
from loop_basics import _read_json
from loop_errors import Halted, NewerPlugin
from loop_halts import EXIT_HALTED
from loop_locks import holder_note
from planning_basics import Bailout
from planning_incoming import rulings_said

# The passes Pilot's halt stops the loop before, by the state's `phase`.
HALT_PASSES = {
    "writing": "plan-writer pass",
    "fixing": "plan-writer fix pass",
    "reviewing": "plan-reviewer pass",
}


class PlanningCourse:
    """`PlanLoop`'s passes in their order, and its end."""

    def _leave_the_pass(self, phase: str, rounds: dict) -> None:
        """A pass whose session a usage limit ended, or one that a newer
        plugin's loop is to begin, left for the rerun: the round it drew given
        back from `rounds`, as they stood before it, unless the pass was over
        and `phase` moved on; and what stands uncommitted in the slice folder
        on the exit's record as `left`, which the rerun's refusal over a dirty
        folder passes."""
        if self.state["phase"] == phase:
            self.state.update(rounds)
        try:
            left = self._slice_dirty_paths()
        except Bailout as e:   # git's; the halt stands without it
            self.log("warning: what stands uncommitted is not known: "
                     f"{' '.join(e.details.split())[:300]}")
            return
        if left:
            self._exit_facts["left"] = left
            self.log("left uncommitted, for the rerun's pass: "
                     + ", ".join(left))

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
        with newer_plugin.goes_on(self, "run"):
            self._run_held()

    def _run_held(self) -> None:
        """The loop under plan.lock, and its exit on record."""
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

        phase, rounds = self.state["phase"], {}     # no pass has drawn one yet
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
        except NewerPlugin as newer:
            self._exit_facts = {"reason": "plugin_version"}
            self._leave_the_pass(phase, rounds)
            newer_plugin.leave_bail(self, newer,
                                    self.slice_dir / "plan_bailout.json")
            raise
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
