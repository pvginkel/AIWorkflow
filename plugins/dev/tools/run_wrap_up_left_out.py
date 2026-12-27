#!/usr/bin/env python3
"""The wrap-up left out of the landing: every base and what it wrote put back, its branches kept
unmerged, and the event that says why and asks to land what it made.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
from pathlib import Path

import asks_checks
import owed
import put_aside
from close_out_fixes import set_left_out
from close_out_labels import tool_labels
from close_out_store import store_path
from close_out_text import _join
from close_out_wrap_up import wrap_up_dropped
from kc_session import _transcript_path
from loop_basics import _clip
from loop_errors import Bailout
from tail_prompts import (
    WRAP_UP_LANDING_BODY,
    WRAP_UP_LANDING_CONSEQUENCE,
    WRAP_UP_LANDING_PROPOSAL,
    WRAP_UP_LEFT_OUT_CONSEQUENCE,
    WRAP_UP_LEFT_OUT_HEADLINE,
    WRAP_UP_LEFT_OUT_OWED,
)


class RunWrapUpLeftOut:
    """How `RunLoop` leaves the wrap-up out."""

    def _wrap_up_leave_out(self, wu: dict, ctx: dict, reason: str) -> None:
        """A soft failure, every time the same: the trees put back and every
        guarded ref where it stood — so no commit of the wrap-up reaches a
        base in any repo, the repos whose gate was green
        included; the wrap-up branches stay, unmerged — the store and the
        criteria taken back, each entry it was given or changed noted with
        what it did there and why
        it was left out (`wrap_up_dropped`, AIWF-143: without the note the
        store taken back reads as one no wrap-up reached), one event entered
        through the driver's own `_report`, and the stage decided. The event
        names what is still owed before the slice goes out, since the run
        stops on that (owed.py). Each
        step is best-effort: the leave-out is what stands between the
        wrap-up and a stopped run, so it cannot be a stop itself.

        Where it left commits on its branches, the event asks to land them:
        its proposal a `fix now` the fixes pass makes on the operator's
        Agree, and its `left_out` record what that landing needs
        — each branch with its cut and its head, and the spec repo's
        commits holding the store as the wrap-up left it and as it stands
        taken back (`_wrap_up_landing`)."""
        reason = " ".join(str(reason).split()) or "an unknown failure"
        self.log(f"[wrap-up] left out of the landing: {reason}")
        wu.pop("green", None)
        try:
            self._wrap_up_settle(wu, ctx)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] the trees could not all be put back ({why})")
        left_at = back_at = None
        if wu.get("store"):
            # the store as the wrap-up left it, read before it is taken back
            try:
                left = json.loads(store_path(self.slice_dir).read_text())
            except (OSError, ValueError) as e:
                left = None
                self.log(f"[wrap-up] the store as it left it could not be "
                         f"read ({e}) — its entries are not noted")
            try:
                left_at, back_at = self._wrap_up_restore_store(wu)
            except Exception as e:
                left = None
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")
            if left is None:
                left_at = None      # nothing a landing could bring back
            else:
                branch = self._wrap_up_branch() if wu.get("repos") else None
                try:
                    wrap_up_dropped(self.slice_dir, wu["entries"], left,
                                    reason, branch)
                except Exception as e:
                    self.log(f"[wrap-up] its entries were not noted ({e})")
        wu["reason"] = reason
        try:
            landing = self._wrap_up_landing(wu, left_at, back_at)
            body = self._wrap_up_event_body(wu)
            if landing is not None:
                body += "\n\n" + WRAP_UP_LANDING_BODY
            eid = self._report(
                "Notable events",
                WRAP_UP_LEFT_OUT_HEADLINE.format(reason=_clip(reason, 300)),
                body,
                consequence=self._wrap_up_consequence(landing is not None),
                provenance="witnessed — the driver's wrap-up stage",
                proposal=None if landing is None else landing["proposal"],
                # The record's, whatever it says the run stops on: the stop
                # asks for each of those itself.
                labels=tool_labels("event", "none") if landing is None
                else None)
            if eid is not None and landing is not None:
                set_left_out(self.slice_dir, eid, landing["record"])
                self.log(f"[wrap-up] {eid} asks to land its branches: "
                         + landing["proposal"])
            put_aside.report(self)      # the event told of what is aside
        except Exception as e:
            self.log(f"[wrap-up] the event was not entered ({e})")
        self._wrap_up_decide(wu, "left_out")
        self.announce("wrap-up left out")

    def _wrap_up_consequence(self, landing: bool) -> str:
        """The left-out event's Consequence, read off the store as it is taken
        back: what the run stops on before anything goes out, where an entry
        is still owed before the push or Acceptance, then what becomes of
        the rest."""
        owed_ids = owed.stops_on(self)
        rest = (WRAP_UP_LANDING_CONSEQUENCE if landing
                else WRAP_UP_LEFT_OUT_CONSEQUENCE)
        if not owed_ids:
            return rest
        return (WRAP_UP_LEFT_OUT_OWED.format(ids=_join(owed_ids))
                + rest.removeprefix("none in this run — "))

    def _wrap_up_landing(self, wu: dict, left_at: str | None,
                         back_at: str | None) -> dict | None:
        """What the left-out event asks to land, where the wrap-up left a
        commit on any of its branches and the store as it left it is on
        record (`left_at`): `{proposal, record}`, the record the event's
        `left_out` — `branches`, a row per repo with a commit on its branch
        (`repo`, `branch`, `cut`, `head`); `store`, the spec repo's commit
        holding the store as the wrap-up left it; `before`, the one holding
        it taken back (`back_at`), so that the two differ by what the wrap-up
        wrote alone; `path`, the store's path in the spec repo at
        both, which a slice's move to `slices/completed/` does not follow;
        and `entries`, the ids it was given. None where there is nothing to
        land."""
        rows = [{"repo": key, "branch": info.get("branch"),
                 "cut": info.get("base"), "head": info.get("head")}
                for key, info in (wu.get("repos") or {}).items()
                if info.get("head") and info.get("base")
                and info["head"] != info["base"]]
        if not rows or not left_at or not back_at:
            return None
        prefix = self.specs_git("rev-parse", "--show-prefix")
        names = ", ".join(f"`{row['branch']}` in {Path(row['repo']).name}"
                          for row in rows)
        return {
            "proposal": _clip(WRAP_UP_LANDING_PROPOSAL.format(branches=names),
                              asks_checks.PROPOSAL_MAX),
            "record": {"branches": rows, "store": left_at,
                       "before": back_at,
                       "path": f"{prefix}{store_path(self.slice_dir).name}",
                       "entries": list(wu.get("entries") or [])}}

    def _wrap_up_event_body(self, wu: dict) -> str:
        """The left-out event's body: where the wrap-up's work can be read."""
        paras: list[str] = []
        repos = wu.get("repos") or {}
        if repos:
            rows = []
            for key, info in repos.items():
                head = info.get("head") or info.get("base") or "?"
                rows.append(f"- `{key}`: `{info.get('branch')}` at "
                            f"`{head[:12]}`, cut from "
                            f"`{(info.get('base') or '?')[:12]}`")
            paras.append("What it committed stays on its branches, unmerged:\n"
                         + "\n".join(rows))
        else:
            paras.append("It was left out before any branch was cut.")
        sid = wu.get("session")
        if sid:
            paras.append(f"Its session: `{sid}`, transcript "
                         f"`{_transcript_path(self.repo_root, sid)}`.")
        if wu.get("store"):
            paras.append("What the wrap-up wrote in the store and the criteria "
                         "is taken back to where it stood in the spec repo's "
                         f"`{wu['store'][:12]}`, but for what has an entry "
                         "owed before the slice goes out, and is in the "
                         "history after that commit.")
        if aside := put_aside.lines(self, "wrap-up"):
            paras.append("What it left uncommitted, or on a base, is put "
                         "aside, and so is what somebody made there meanwhile, "
                         "since nothing tells the two apart:\n"
                         + "\n".join(aside))
        return "\n\n".join(paras)
