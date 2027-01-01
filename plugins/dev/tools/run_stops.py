#!/usr/bin/env python3
"""How a run stops: a bail, an error or a question to the operator, with its
bailout.json, its document and its row in state.json; a halt, which is neither; and how it is
left to a newer plugin's driver, which goes on with it at once. And the question that a killed
or interrupted driver never put, which the next start puts first. The event that each bail
becomes in the close-out report is run_report.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import sys
from datetime import datetime

import loop_basics
import newer_plugin
import run_questions
from driver_config import BAIL_DETAILS_CAP
from loop_basics import _clip, _read_json
from loop_errors import Bailout, Halted, NewerPlugin
from loop_halts import EXIT_HALTED, halt_cause, halt_facts
from step_lists import BAIL_TRACKS, resume_why


class RunStops:
    """`RunLoop`'s stops."""

    def _bail(self, bail: Bailout) -> None:
        # `run_phase` is left at the stage the run stopped in — that is what
        # `--resume` re-enters in `_run`, instead of replaying the ladder after
        # the phases from the top. The stop itself is on record
        # in `bailouts` and in bailout.json.
        # bailout.json is unlinked on resume; the count lives here so the
        # close-out header can say how often the run stopped, and the details
        # with the stage so the resume can write the stop into the report
        # (`_report_bailouts`).
        # An operator question's document first, so that the records below
        # name it: rendered into the slice's asks/ for the run-slice session
        # to register. One that cannot be written is logged, and the stop
        # stands without it — nothing here may mask the bail.
        self._stand_as_left()
        document = None
        if bail.question:
            try:
                document = str(run_questions.render_question_document(
                    self.slice_dir, bail, self.state.get("step")))
                self.log(f"the question's document: {document}")
            except Exception as e:
                self.log(f"the question's document was not written: {e}")
        payload = {
            "reason": bail.reason,
            "phase": bail.phase,
            "details": bail.details,
            "question": bail.question,
            "document": document,
            # slice-relative: the files the session attaches to the document
            "attach": bail.attach,
            "ts": loop_basics._now_iso(),
        }
        # Before the state's record: a resume that finds that, and no exit
        # after it, puts the question from this file (`_unasked`).
        with open(self.slice_dir / "bailout.json", "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        self.state.setdefault("bailouts", []).append(
            {"reason": bail.reason, "phase": bail.phase,
             "question": bail.question, "ts": payload["ts"],
             "run_phase": self.state.get("run_phase"),
             "details": _clip(bail.details, BAIL_DETAILS_CAP),
             "document": document, "attach": bail.attach,
             **({"about": bail.about} if bail.about else {})})
        self._save_state()
        # The round the resume starts follows this stop.
        track = (f"P{bail.phase}" if bail.phase
                 else BAIL_TRACKS.get(self.state.get("run_phase")))
        if track is not None:
            self._why_next(track, resume_why(bail))
        # After bailout.json, so the header names the stage the run stopped
        # in. The rendered files are left as they are — a bail commits
        # nothing — and nothing here may mask the bail or change its code.
        try:
            self._render_report()
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"close-out not rendered: {why}")
        kind = "OPERATOR QUESTION" if bail.question else "BAIL-OUT"
        self.log(f"{kind} ({bail.reason}): {bail.details[:300]}")
        self.log(f"wrote {self.slice_dir / 'bailout.json'}; "
                 "resume with --resume after resolving")
        print(f"{kind} ({bail.reason}) — see "
              f"{self.slice_dir / 'bailout.json'}", file=sys.stderr)
        sys.exit(4 if bail.question else 3)

    def _leave_to(self, newer: NewerPlugin) -> None:
        """The run, or its fixes pass, for the newer plugin's driver to take
        up (newer_plugin.py). Not a stop: no row in `bailouts`, no close-out
        render, no branch restored, and `run_phase` left where a resume
        re-enters, as at a halt."""
        newer_plugin.leave_bail(self, newer, self.slice_dir / "bailout.json",
                                phase=None, question=False, document=None,
                                attach=[])
        self._save_state()

    def _stand_as_left(self) -> None:
        """The run's rows beside its repos as it ends or stops
        (`delivery_repos.stand`): what a session committed behind the last step is in
        them, and a run that is over leaves none but for what still waits. One
        that ended before it had looked at its repos, as a refused one, leaves
        what is there. Never a failure: it may not mask the end."""
        try:
            if self._looked:
                self._stand()
        except Exception as e:
            self.log("what waits for a push was not noted beside the run's "
                     f"repos ({getattr(e, 'details', None) or e})")

    def _note_untold(self, stops: list[dict] | None) -> None:
        """The last of `stops`, a question, marked `untold` where the driver
        that put it was interrupted, or killed, before its exit said so: only an
        exit 4 has the session register it. Read before the exit is cleared."""
        last, started = (stops or [{}])[-1], (
            self.state.get("driver") or {}).get("started")
        if last.get("question") and started and (
                self.state.get("exit") or {}).get("code") != 4 \
                and datetime.fromisoformat(last["ts"]) \
                >= datetime.fromisoformat(started):
            last["untold"] = True

    @staticmethod
    def _last_question(state: dict) -> dict | None:
        """The last question on record, whatever stops came behind it."""
        return next((row for row in reversed(state.get("bailouts") or ())
                     if row.get("question")), None)

    def _unasked(self) -> bool:
        """Whether a question is on record that nobody was asked: its driver was
        killed, or interrupted, before an exit 4 put it, which alone has it
        asked. A resume would take what it finds in the plan for the answer. It
        is `untold` on record from here on, until an exit 4 puts it, over any
        number of starts that end before they do."""
        row = self._last_question(self.state)
        if row is None:
            return False
        if row is self.state["bailouts"][-1]:
            self._note_untold(self.state["bailouts"])
        return bool(row.get("untold"))

    def _put_again(self, row: dict) -> None:
        """bailout.json with the question `row` as it was put, where a later
        stop's is there by now."""
        path = self.slice_dir / "bailout.json"
        if (_read_json(path) or {}).get("ts") == row["ts"]:
            return
        path.write_text(json.dumps({
            key: row.get(key) for key in ("reason", "phase", "details",
                                          "question", "document", "attach",
                                          "ts")}, indent=2) + "\n")

    def _halt(self, halt: Halted) -> None:
        """Pilot's halt, met at a safe point, or the account's usage limit,
        met by a session (`UsageLimitHalt`): the stop on record in `halts`
        — where, the limit where it was one, the stage, when — and exit
        EXIT_HALTED. Not a bail: no bailout.json, no close-out render, nothing
        for the report; the run is not over, and `--resume` carries on from
        the stage it stopped in once the file is gone or the limit has
        reset."""
        self._stand_as_left()
        self.state.setdefault("halts", []).append(
            {**halt_facts(halt), "run_phase": self.state.get("run_phase"),
             "ts": loop_basics._now_iso()})
        self._save_state()
        cause, lifts = halt_cause(halt)
        self.log(f"HALTED {halt.where}: {cause} — state.json is current; "
                 f"resume with --resume {lifts}")
        print(f"Halted {halt.where}: {cause} — resume with --resume {lifts}.",
              file=sys.stderr)
        sys.exit(EXIT_HALTED)
