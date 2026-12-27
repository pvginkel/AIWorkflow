#!/usr/bin/env python3
"""The driver's part in the slice's close-out report (${CLAUDE_PLUGIN_ROOT}/docs/close-out.md).

It makes the report where the plan loop did not; enters its own events, among them each stop
of the run, which the resume after it writes; renders it after the wrap-up, before the docs, at
every bail and at completion; stamps the header at completion; and commits it. The commit
before a dispatch, by which a role's own commit of the store holds its entries alone, is
run_sessions.py's. A render or a write that the tool refuses is logged, never a stop.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Sequence
from pathlib import Path

import loop_basics
from close_out_document import render_report, stamp_header
from close_out_store import (
    ReportError,
    append_entry,
    init_report,
    record_path,
    store_path,
)
from driver_config import BAIL_STAGES
from loop_errors import Bailout


class RunReport:
    """The close-out report, as `RunLoop` makes, fills, renders and commits it."""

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

    def _ensure_report(self) -> None:
        """The report exists from here on — its store, created and committed
        by the driver when the plan loop left none (a slice planned before
        the report existed). Idempotent, so a resume picks one up mid-run
        rather than running without."""
        # Asserted before the store is written, not before the commit: a
        # report created onto the wrong branch and bailed on would be found
        # by the resume and never committed at all.
        self._assert_spec_on_base()
        store = store_path(self.slice_dir)
        try:
            created = init_report(self.slice_dir)
        except ReportError as e:
            raise Bailout("protocol_failure", details=str(e)) from None
        if created:
            self.specs_git("add", str(store))
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: close-out report")
            self.log(f"created {store.name}")
            self._push_spec()

    def _report_bailouts(self) -> None:
        """Every stop of this run becomes an event entry, written by the
        resume that follows it, at its first dispatch (`_spawn`) — the
        first moment the report exists and the stop is known to be over; it
        is committed before that dispatch (`_commit_own_entries`). A resume
        that dispatches nothing writes it at completion.

        A stop the report did not carry left its Events saying the run
        recorded no bail-out beneath a header counting one. Each `bailouts`
        row is marked `reported` once its entry is in, so a stop is written
        exactly once across any number of resumes and every later call
        costs one list filter; a row whose entry could not be written is
        tried again next time."""
        rows = [row for row in self.state.get("bailouts") or []
                if isinstance(row, dict) and not row.get("reported")]
        for row in rows:
            phase = row.get("phase")
            where = (f"in P{phase}" if phase else
                     BAIL_STAGES.get(row.get("run_phase"), "outside any phase"))
            question = bool(row.get("question"))
            # A run role's action (AIWF-266) is a question-class stop of its
            # own words: the run paused on an act outside it.
            action = question and row.get("reason") == "run_action"
            headline = (f"Run paused for an action outside the run {where}"
                        if action else
                        f"Run paused for an operator question {where}"
                        if question else
                        f"Run stopped ({row.get('reason')}) {where}")
            details = str(row.get("details") or "").strip()
            if details:
                quoted = "\n".join(f"> {line}" if line.strip() else ">"
                                   for line in details.splitlines())
                said = ("The action, as the driver recorded it:"
                        if action else
                        "The question, as the driver recorded it:"
                        if question else
                        f"The driver's bail (`{row.get('reason')}`), as it "
                        "recorded it:") + "\n\n" + quoted
            else:
                said = ("The bail record predates the details it keeps now; "
                        "the stop is in full in log.txt.")
            stopped = str(row.get("ts") or "?")[:16].replace("T", " ")
            resumed = loop_basics._now_iso()[:16].replace("T", " ")
            eid = self._report(
                "Notable events", headline,
                f"{said}\n\nStopped {stopped}; resumed {resumed}.",
                consequence=("none the loop acts on — the action was done "
                             "and what was pasted back was in before the run "
                             "resumed where it paused; recorded so the "
                             "report accounts for every stop the run header "
                             "counts." if action else
                             "none the loop acts on — the answer was in "
                             "before the run resumed where it paused; "
                             "recorded so the report accounts for every stop "
                             "the run header counts." if question else
                             "none the loop acts on — what the stop needed "
                             "was settled outside the run before it resumed "
                             "where it stopped; recorded so the report "
                             "accounts for every stop the run header "
                             "counts."),
                provenance="witnessed — the driver's bail record in "
                           "state.json")
            if eid is not None:
                row["reported"] = True
                self._save_state()

    def _render_report(self) -> None:
        """close-out.md and close-out-record.md rendered from the store —
        before the doc phase, at every bail and at completion. Idempotent, and
        never a failure: a report an agent broke is logged, the run goes on."""
        try:
            self.log("close-out rendered: " + render_report(
                self.slice_dir, step=self.state.get("step")))
        except ReportError as e:
            self.log(f"close-out not rendered: {e}")

    def _stamp_report(self) -> None:
        """Render, then the run header from the completed state;
        /dev:run-slice renders once more after it closes the slice. Never a
        failure — the run is done whatever the report's state."""
        self._render_report()
        try:
            self.log(stamp_header(self.slice_dir))
        except ReportError as e:
            self.log(f"close-out header not stamped: {e}")
