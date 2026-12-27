#!/usr/bin/env python3
"""The driver's own entries in the close-out report.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from close_out_store import ReportError, append_entry


class RunReport:
    """What `RunLoop` enters in the close-out report."""

    def _report(self, section: str, headline: str, body: str,
                consequence: str, provenance: str | None = None,
                proposal: str | None = None,
                labels: dict | None = None, options=None,
                recommend: str | None = None) -> str | None:
        """The driver's own close-out entries — deterministic events the
        operator should see without reading the log, each with the stock
        consequence line its event carries; `labels` where the kind is one
        the tool does not label itself, or where the driver knows better;
        a decision's `options` and the one it `recommend`s. A report an
        agent removed is logged, never a bail: the run's outcome does not
        hang on its narrative. Returns the entry's id, None when it was not
        written."""
        try:
            eid = append_entry(self.slice_dir, section, headline, body,
                               consequence=consequence, provenance=provenance,
                               proposal=proposal, labels=labels,
                               options=options, recommend=recommend)
        except ReportError as e:
            self.log(f"close-out entry not written ({e}): {headline}")
            return None
        self.log(f"close-out {eid}: {headline}")
        return eid
