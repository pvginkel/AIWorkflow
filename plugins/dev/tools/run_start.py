#!/usr/bin/env python3
"""What a run is refused for as it starts: an agent that the plugin lacks, a plan or a
criteria file that is missing or does not parse, a plan with nothing to do, uncommitted
changes, or another driver that still runs this slice. A start that Pilot's halt refuses first
ends what a killed driver left running. The fixes pass refuses to start by some of the same.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import sys

import delivery_commands
import kc_session
from driver_config import REQUIRED_AGENTS
from loop_basics import _read_json
from loop_locks import ignore_run_lock, recorded_driver_live
from plan_phases import parse_plan


class RunStart:
    """What `RunLoop` refuses to start on."""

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

    def _end_left_halted(self) -> None:
        """What a driver killed alone left running, ended by a start that
        Pilot's halt refuses: a wrapper pushes under the halt too, and nobody
        starts again before it is lifted. Said on stderr, since such a start
        writes nothing, its log line included: the next one counts the killed
        driver's last step up to the log's last write."""
        delivery_commands.end_left(self, lambda line: print(line, file=sys.stderr))
