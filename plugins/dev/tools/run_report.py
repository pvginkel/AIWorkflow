#!/usr/bin/env python3
"""The driver's own entries in the close-out report, and its commit.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Sequence
from pathlib import Path

from close_out_store import ReportError, append_entry, record_path, store_path


class RunReport:
    """What `RunLoop` enters in the close-out report, and how it commits it."""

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

    def _commit_report(self, message: str, label: str = "[wrap-up]",
                       also: Sequence[Path] = ()) -> str:
        """Commit the report — the store and the files rendered from it, and
        with them the slice's files in `also` — where any changed, staged and
        committed by name on the spec tree's
        base, as the driver's own report commit is; return the spec repo's
        commit it now stands at. `label` heads the log line."""
        paths = [str(p) for p in (store_path(self.slice_dir), self.report_path,
                                  record_path(self.slice_dir), *also)
                 # one a render removed is committed as removed
                 if p.exists() or self.specs_git("ls-files", "--", str(p)).strip()]
        self._assert_spec_on_base()
        changed = self.specs_git("status", "--porcelain", "--", *paths) if paths else ""
        if changed:
            self.specs_git("add", "--", *paths)
            self.specs_git("commit", "-m", message, "--", *paths)
            # the files the commit took, by name: a report with no ask has
            # no close-out.md
            took = {Path(line[3:].strip().strip('"')).name
                    for line in changed.splitlines() if line.strip()}
            names = [Path(p).name for p in paths if Path(p).name in took]
            self.log(f"{label} committed {', '.join(names) or 'the close-out report'}: "
                     f"{message}")
            self._push_spec()
        return self.specs_git("rev-parse", "HEAD")
