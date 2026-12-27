#!/usr/bin/env python3
"""What a session of the wrap-up's wrote in the close-out report's store and in the acceptance
criteria, taken back: a left-out wrap-up's, and a stopped one's or a fixes pass's that starts over
(take_back.py).

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
import textwrap

import take_back
from close_out_labels import tool_labels
from close_out_store import store_path
from close_out_text import _join
from loop_basics import _read_json
from loop_errors import Bailout


class RunTakeBack:
    """What `RunLoop` takes back of a wrap-up's writes."""

    def _criteria_at(self, sha: str) -> dict | None:
        """verification.json as the spec repo's commit `sha` holds it; None
        where it holds none, or none that reads."""
        name = self.verification_path.name
        if not self.specs_git("ls-tree", "--name-only", sha, "--",
                              name).strip():
            return None
        try:
            doc = json.loads(self.specs_git("show", f"{sha}:./{name}"))
        except ValueError:
            return None
        return doc if isinstance(doc, dict) else None

    def _note_criteria(self, wu: dict) -> None:
        """What the wrap-up's session left of the criteria, on its record as
        the session ends: `reworded`, `added` and `removed`, which one changed
        by hand after it is told from (`take_back.criteria`). Never a failure:
        without the record, as where the file does not read, the driver takes
        back every one worded otherwise."""
        try:
            now = _read_json(self.verification_path)
            if now is not None or not self.verification_path.exists():
                wu.update(take_back.left(self._criteria_at(wu["store"]), now))
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log("[wrap-up] the criteria its session left were not read "
                     f"({why})")
        self._save_state()

    def _wrap_up_restore_store(self, rec: dict, what: str = "the wrap-up",
                               label: str = "[wrap-up]",
                               criteria: bool = True
                               ) -> tuple[str | None, str]:
        """What the wrap-up wrote in the store since `rec["store"]`, the spec
        repo's commit it stood at before the session, taken back, and with
        `criteria` what it made of the acceptance criteria; what anyone else
        wrote there since stays, and what has an entry owed (take_back.py).
        Both files are committed as they stand
        first, so that what goes is in the history, then rendered and
        committed as they are after it. Returns the two commits, the first
        None where it could not be made. The fixes pass takes its session's
        writes back the same way, `what` and `label` naming it."""
        sha = rec["store"]
        also = (self.verification_path,) if criteria else ()
        left_at = None
        try:
            left_at = self._commit_report(
                f"slice {self.slice_num}: close-out report as {what} left it, "
                "before it is taken back", label=label, also=also)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"{label} the store as {what} left it was not committed "
                     f"({why})")
        stay = take_back.take_store(self.slice_dir, json.loads(self.specs_git(
            "show", f"{sha}:./{store_path(self.slice_dir).name}")))
        before = self._criteria_at(sha) if criteria else None
        if before:
            self._take_criteria(rec, before, what, label,
                                left_at[:12] if left_at else "no commit")
        self._render_report()
        back_at = self._commit_report(
            f"slice {self.slice_num}: close-out report back to "
            f"where it stood before {what} ({sha[:12]})", label=label,
            also=also)
        self.log(f"{label} the store is back to {sha[:12]}"
                 + (f", with what others wrote since on {_join(stay)}"
                    if stay else ""))
        return left_at, back_at

    def _take_criteria(self, rec: dict, before: dict, what: str, label: str,
                       held: str) -> None:
        """What `what` made of the criteria since `before` taken back
        (`take_back.take_criteria`), a line of the log each, `held` the spec
        repo's commit with the file as it stood until then. Where the driver
        died with the session, one the operator changed over the stop goes
        back with the session's own, and the slice is ruled on words they had
        replaced: an event of the report says so, entered first, so that no
        kill in between leaves the file changed and nothing said."""
        session = rec if "reworded" in rec else None
        now = _read_json(self.verification_path)
        if session is None and isinstance(now, dict) and isinstance(
                now.get("items"), list):
            self._report_criteria_back(
                take_back.criteria(before, now)[1], what, held)
        taken = take_back.take_criteria(self.slice_dir, before, session)
        for vid in taken.reworded:
            self.log(f"{label} criterion {vid} is worded as it was before "
                     f"{what} again; what that replaced is in {held}")
        for vid in taken.returned:
            self.log(f"{label} criterion {vid} is there again as it was before "
                     f"{what}; the file without it is in {held}")
        for vid in taken.gone:
            self.log(f"{label} criterion {vid}, which {what} added, is taken "
                     f"out; it is in {held}")
        for vid in taken.unknown:
            self.log(f"{label} criterion {vid} came since {what} began, and "
                     "nothing says who added it: it stays")

    def _report_criteria_back(self, taken: take_back.Taken, what: str,
                              held: str) -> None:
        """The event of a report on criteria that went back over a driver's
        death, with each one's two wordings (`_take_criteria`). Of the record,
        as the left-out wrap-up's is: the stage starts over behind it, and
        would settle an entry of its own list."""
        def words(item: dict) -> str:
            return textwrap.indent(str(item.get("description") or "(no words)"),
                                   "> ", lambda line: True)

        rows = {vid: f"**{vid}** read:\n\n{words(now)}\n\nand reads again:\n\n"
                     f"{words(was)}"
                for vid, (now, was) in taken.reworded.items()}
        rows |= {vid: f"**{vid}** was gone, and reads again:\n\n{words(was)}"
                 for vid, was in taken.returned.items()}
        if not rows:
            return
        headline = ("Acceptance criteria went back to what they were before "
                    f"{what}: {_join(list(rows))}")
        said = "\n\n".join(rows.values())
        if any(entry.get("headline") == headline
               and said in "\n".join(entry.get("body") or ())
               for entry in (_read_json(store_path(self.slice_dir)) or {}).get(
                   "entries") or ()):
            return      # a kill fell between this and the file
        self._report(
            "Notable events", headline,
            f"The driver died while {what} worked, so nothing says which of "
            "them its session had changed and which were changed by hand since. "
            "All went back, whoever changed them. The file as it stood until "
            f"then is in the spec repo's `{held}`.\n\n{said}",
            consequence="acceptance rules the slice on them as they read again: "
                        "what you had worded, taken out or put in their place "
                        "over that stop is yours to write once more",
            provenance="witnessed — the driver's wrap-up stage",
            labels=tool_labels("event", "none"))
