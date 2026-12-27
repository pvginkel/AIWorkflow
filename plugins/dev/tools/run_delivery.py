#!/usr/bin/env python3
"""What the run has of Delivery beside delivery.py and its modules, which take the loop: the calls
into them, the project's commands they run, and the devlock, which Delivery takes and Acceptance
keeps. What a red of Delivery comes to is run_delivery_reds.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Callable
from pathlib import Path

import delivery
import delivery_commands
import delivery_gate
import delivery_repos
import loop_basics
import owed
from failed_tests import failed_tests_env
from gate_commands import REPO_GATE_ARGV
from loop_halts import halt_requested
from run_questions import check_results


class RunDelivery:
    """Delivery as `RunLoop` calls it, and what it calls of `RunLoop`."""

    def _owed_hold(self) -> None:
        owed.hold(self)

    def _check_results(self, check: str | None) -> list[tuple[str, bool, str]]:
        return check_results(check, self.repo_root, self.spec_root)

    def _finish_delivery_fixer(self) -> None:
        delivery_gate.finish_open_round(self)

    def _deliver(self) -> bool:
        return delivery.deliver(self)

    def _delivery_exec(self, cmd: str, cwd: Path, env: dict[str, str],
                       log_path: Path, halt_where: str | None) -> int | None:
        """One of the project's delivery commands: the seam its tests
        replace."""
        return delivery_commands.execute(self, cmd, cwd, env, log_path, halt_where)

    @staticmethod
    def _delivery_tests(log_path: Path) -> dict[str, str]:
        """The variable that names the file a red build's failing tests go
        into, that file removed first (`failed_tests_env`)."""
        return failed_tests_env(REPO_GATE_ARGV, log_path) or {}

    @staticmethod
    def _now() -> str:
        return loop_basics._now_iso()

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

    def _stand(self, *args) -> None:
        delivery_repos.stand(self, *args)
