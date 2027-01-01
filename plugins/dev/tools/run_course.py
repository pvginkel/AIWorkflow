#!/usr/bin/env python3
"""The course of a run, from the lock it takes to its end.

A start is refused, or it takes the record over: the last driver's exit is cleared, what
that one left running is ended, and a resume goes on in the stage the run stopped in. Then
the steps, in this order: the plan's phases, the refactoring of what they grew, the full test
run, the slice review, the wrap-up, the docs, Delivery and Acceptance. The plan is the queue
all along: a phase that a step appended, or that the operator added, runs before the run goes
on, and is reviewed and documented in its turn. Everything that writes is over before anything
goes out. What a step does stands in a module of its own.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import sys

import delivery_commands
import delivery_repos
import delivery_rounds
import fixes_delivery
import kc_environment
import loop_basics
import loop_halts
import newer_plugin
import over_a_stop
import owed
import push_ask
import put_aside
import run_tail
import slice_commits
from close_out_store import ReportError
from close_out_worklist import counts_line, entry_counts
from detached_run import _exit_status
from driver_config import PAST_REVIEW
from kc_session import _orchestrator_record
from loop_basics import _read_json
from loop_errors import Bailout, Halted, NewerPlugin
from loop_halts import EXIT_HALTED, halt_requested
from loop_locks import note_fields
from plugin_install import plugin_version


class RunCourse:
    """`RunLoop`'s steps, in their order."""

    def run(self) -> None:
        """The slice's run record takes one driver at a time; everything the
        run does happens inside that hold, which a newer plugin's driver takes
        after this one (newer_plugin.py)."""
        with newer_plugin.goes_on(self, "run", "--resume"):
            self._run_held()

    def _run_held(self) -> None:
        """The run under run.lock, and its exit on record."""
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
            self._end_left_halted()
            print(f"Halted: {loop_halts.HALT_FILE} is present — Pilot's halt holds, and "
                  "the run does not start. Run the same command again once "
                  "the file is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
        unasked = False
        if self.state_path.exists():
            if not self.resume:
                print(f"Error: {self.state_path} exists. Pass --resume to "
                      "continue, or delete state.json to restart.",
                      file=sys.stderr)
                sys.exit(2)
            unasked = self._take_over()
        self._owns_state = True
        if not self.state:
            self.state = self._new_state()
        if self.step:
            self.state["step"] = self.step
        push_ask.launched(self)
        if not unasked:
            (self.slice_dir / "bailout.json").unlink(missing_ok=True)

        # A resume re-enters the stage the bail left off in rather than
        # replaying the ladder after the phases from the top.
        resume_at = self.state.get("run_phase") if self.resume else None

        try:
            self._start_run(unasked)
            self._run_steps(resume_at)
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
        except NewerPlugin as newer:
            self.devlock.release(self.log)
            self._stand_as_left()
            self._leave_to(newer)
            raise

        self._end_run()

    def _take_over(self) -> bool:
        """This driver takes over the record of a run that stopped, and ends
        what the last one left running: whether a question stands on that
        record that nobody was asked (`_unasked`)."""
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
        delivery_commands.end_left(self)
        self._end_take()
        self._read_test_rounds()
        return unasked

    def _new_state(self) -> dict:
        """The record of a run that begins here."""
        return {
            "slice": self.slice_name,
            "created_at": loop_basics._now_iso(),
            "plugin_version": plugin_version(),
            "orchestrator": _orchestrator_record(),
            # The driver as run.lock's note names it, on disk with the
            # state's first save — before the start is reported.
            "driver": dict(self._slice_lock.driver),
            "run_phase": "phases",
            # its full test run can leave out an app the slice did not change
            "by_app": True,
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

    def _start_run(self, unasked: bool) -> None:
        """The run made ready for its first dispatch: what it is refused for,
        its start reported, then what it needs, the repos' setup last. A
        question on record that nobody was asked (`unasked`) is put instead,
        and the run is over."""
        began = run_tail.begun_before(self.state)
        if began:
            # Reported as started first, so that a `wait` tells the
            # session of the stop as of any other.
            if self.on_start is not None:
                self.on_start()
            run_tail.refuse(self, began)
        # Forced here, inside `_run`'s try: everything downstream reads it, and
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

    def _run_steps(self, resume_at: str | None) -> None:
        """The steps in their order, from what a stop left open to the last
        look before the run ends; `resume_at` is the step a resume goes on
        in."""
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
            delivery_repos.note(self)
            # `red_since`: its gate met a red no full test run has seen
            if (self.state.get("gate_sweep") or {}).get("red_since") \
                    or self._has_unfinished_phase():
                continue
            self._doc_phase()
            delivery_repos.note(self)
            if self._has_unfinished_phase():
                continue
            if self._deliver() or self._acceptance():
                continue
            over = self._all_out()

    def _end_run(self) -> None:
        """The record of a run that is complete, its last words, and the
        driver's exit."""
        self.state["run_phase"] = "done"
        self.state["in_flight"] = None      # one no round was left to take up
        self._save_state()
        for root, base in self._touched_roots():
            # what the next slice puts there is not this one's
            slice_commits.leave_base(self, root, base)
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

    def _all_out(self) -> bool:
        """The last look before the run ends: the plan holds no phase to run,
        one added in the push check's nudge included, and Delivery left
        nothing to push."""
        return not (self._has_unfinished_phase() or delivery_rounds.owes(self))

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
