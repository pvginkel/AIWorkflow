#!/usr/bin/env python3
"""The spec repo's push as the run loop makes it, after each commit of its own there and after
each session it dispatched. One that it could not make, or was not permitted to, is
state.json's `spec_unpushed` until one lands, and `status` prints it. The push itself, and who
may make it, is spec_repo_push.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import spec_repo_push
from loop_errors import Bailout
from spec_repo_push import settle_spec_push, spec_push_refusal


class RunSpecPush:
    """`RunLoop`'s push of the spec repo."""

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
            record = spec_repo_push.push_spec(root, refused=refused,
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
