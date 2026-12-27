#!/usr/bin/env python3
"""The project a run works for: its code repo, which a dry run can move to another; what the
repo's `.aiworkflowrc` says, read once, but for `push.enabled`; and the devlock that it names.
project_config.py has the settings.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import sys
from pathlib import Path

import project_config
from loop_errors import Bailout
from loop_locks import DevLock


class RunProject:
    """The project's contract, as `RunLoop` reads it."""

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

    @property
    def devlock(self) -> DevLock:
        if self._devlock is None:
            self._devlock = DevLock(self.cfg.devlock_lease)
        return self._devlock
