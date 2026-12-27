#!/usr/bin/env python3
"""What the fixes pass records of each entry behind its delivery: ruled done with the commit as
the upstream holds it, or carded with what became of it; a left-out wrap-up's landing among
them.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
import json
from collections.abc import Iterable
from pathlib import Path

import close_out_fixes
import fixes_commits
import fixes_fate
import fixes_shared
import loop_basics
import put_aside
import slice_commits
from close_out_fixes import fix_carded, fixes_card, unasked
from close_out_store import ReportError, store_path
from close_out_text import _join
from close_out_wrap_up import restore_wrap_up_writes
from loop_basics import _read_json
from loop_errors import Bailout


class RunFixesRecord:
    """The record of `RunLoop`'s fixes pass."""

    def _fixes_record(self, fx: dict) -> None:
        """The record, the driver's, through close_out_fixes's functions: each
        landed fix ruled done with what was fixed, the gate on record, how its
        push ended and the commit as the upstream holds it (`fixes_landed`);
        a left-out
        wrap-up's landing ruled done, and what it wrote to the store brought
        back; each entry that did not land carded — the wrap-up's own card
        request kept, else the driver's (`fixes_card`) — its ruling left
        without a `did` for the continuation to file the card. Then the
        report rendered and committed. Idempotent over a pick-up: an entry
        recorded already is passed over."""
        ruled = {e.get("id"): e for e in (_read_json(store_path(
                     self.slice_dir)) or {}).get("entries") or []
                 if isinstance(e, dict) and (e.get("ruling") or {}).get("did")}
        for eid, ent in fx["entries"].items():
            if ent.get("written"):
                continue
            if ent["state"] == "pending" and eid in ruled:
                # recorded before a stop cut the pass short of saying so
                ent.update(state="landed", commit=(
                    (ruled[eid].get("strike") or {}).get("commit")
                    or ent.get("commit")))
            if ent["state"] == "pending":
                if ent["landing"]:
                    self._fixes_record_landing(fx, eid, ent)
                else:
                    self._fixes_record_fix(fx, eid, ent)
            if ent["state"] == "carded" and ent.get("card") == "driver":
                try:
                    fixes_card(self.slice_dir, eid, ent["reason"] or "")
                except ReportError as e:
                    self.log(f"[fixes] {eid}'s card request not written ({e})")
            if ent["state"] == "carded":
                with contextlib.suppress(ReportError):
                    fix_carded(self.slice_dir, eid)
            ent["written"] = True
            self._save_state()
        put_aside.report(self)      # but for what a card named
        # What the pass entered, and nobody has read: the document is answered.
        try:
            fx["asks"] = unasked(self.slice_dir, fx.get("known"))
        except ReportError as e:
            self.log(f"[fixes] what it entered was not read ({e})")
        self._render_report()
        try:
            self._commit_report(f"slice {self.slice_num}: close-out report "
                                "after the fixes pass", label="[fixes]")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] close-out report not committed ({why})")
        states = [ent["state"] for ent in fx["entries"].values()]
        fx["outcome"] = ("landed" if "carded" not in states
                         else "carded" if "landed" not in states else "partial")
        fx["stage"] = "done"
        fx["ended_at"] = loop_basics._now_iso()
        self._save_state()

    def _fixes_went(self, fx: dict, keys: Iterable[str]) -> str:
        """The gate over the fixes in the repos `keys` and how their pushes
        ended, as the record of a fix says it."""
        repos = list(dict.fromkeys(keys))
        return "; ".join(
            (f"{Path(key).name}: " if len(repos) > 1 else "")
            + f"{fixes_fate.gated(self, fx, key)}, "
            + fixes_fate.went(self, fx, key) for key in repos)

    def _fixes_rule(self, eid: str, did: str, key: str, sha: str,
                    pushed: bool) -> None:
        """`fixes_landed` with the commit as the upstream holds it; one the
        upstream does not hold — a project that does not push, a spec push
        not granted — is named in `did` instead, and so said."""
        if pushed:
            try:
                close_out_fixes.fixes_landed(self.slice_dir, eid, did, commit=sha, repo=key)
                return
            except ReportError as e:
                self.log(f"[fixes] {eid}'s commit not recorded on its upstream "
                         f"({e})")
        close_out_fixes.fixes_landed(self.slice_dir, eid,
                                     f"{did} — `{sha[:12]}` is not on its upstream, so no commit "
                                     "is recorded")

    def _fixes_record_fix(self, fx: dict, eid: str, ent: dict) -> None:
        """An entry whose every commit is on origin, or on the base of a
        project that does not push, ruled carried out; any other carded, with
        what became of each (`fixes_fate.fate`), and one that a commit
        names of which nobody can say whose it is (`fixes_shared.unsure`)."""
        at, beside = fixes_fate.fate(fx, eid), fixes_shared.unsure(fx, eid)
        spec = [(str(self.spec_root), sha)
                for sha, subject in fx.get("spec_commits") or []
                if fixes_commits.names_entry(subject, eid)]
        back = [(key, sha) for key, sha in spec if slice_commits.stands(
            self, self.spec_root, sha, self._base_branch(self.spec_root))
            is False]
        if at.left or at.gone or at.undone or back or beside:
            ent.update(state="carded", card="driver",
                       reason=fixes_fate.why_carded(
                           self, fx, at, [row for row in spec if row not in back],
                           back, beside))
            return
        mine = at.landed + at.there + spec
        if not mine:
            ent.update(state="carded", card="driver",
                       reason=fx.get("reason") or "the wrap-up left it with no "
                                                  "fix and no card request")
            return
        named = "; ".join(
            f"`{sha[:12]}` in {Path(key).name}"
            + (", a commit of origin's that had the same change"
               if (key, sha) in at.there else "") for key, sha in mine)
        key, sha = mine[0] if at.landed or at.there else mine[-1]
        pushed = (sha in fx["repos"][key].get("out", ()) if at.landed
                  else bool(at.there) or not self.state.get("spec_unpushed"))
        did = f"fixed in the fixes pass: {named} — " + (
            self._fixes_went(fx, [key for key, _ in at.landed]) if at.landed
            else "nothing of the pass's was left to push there" if at.there
            else "no gate of the fixes pass covers the spec repo")
        ent.update(commit=sha, repo=key)    # for a stop behind the ruling
        self._save_state()
        try:
            self._fixes_rule(eid, did, key, sha, pushed)
        except ReportError as e:
            self.log(f"[fixes] {eid} not recorded ({e})")
            ent.update(state="carded", card="driver",
                       reason=f"its fix landed in {named}, and its record could "
                              f"not be written: {e}")
            return
        ent.update(state="landed", commit=sha, repo=key)
        self.log(f"[fixes] {eid} landed: {named}")

    def _fixes_record_landing(self, fx: dict, eid: str, ent: dict) -> None:
        """A left-out wrap-up's landing, recorded: its picks landed, what it
        wrote to the store comes back over the store as it stands — every
        commit its strikes name remapped to the one that landed, the
        operator's rulings standing (`restore_wrap_up_writes`) — and the
        event is ruled done, naming what landed. A pick that somebody took out
        over a stop is named as that, and what its commit was to have fixed is
        not struck."""
        rows = [(key, old, new) for key, pairs in
                ((fx.get("picked") or {}).get(eid) or {}).items()
                for old, new in pairs]
        at = fixes_fate.picks(fx, eid)
        there = [*at.landed, *at.there]
        if not there or at.left:
            ent.update(state="carded", card="driver",
                       reason=fixes_fate.why_carded(self, fx, at)
                       if rows else "its branches were not picked")
            return
        # the picks as their branch holds them now (`fixes_commits._read`)
        same = {(key, sha): by for key, info in fx["repos"].items()
                for sha, _, by in info.get("there") or ()}
        rows = [(key, old, same.get((key, new), new)) for key, old, new in rows]
        final = {old: new for key, old, new in rows if (key, new) in there}
        dropped = [old for _, old, _ in rows if old not in final]
        picked = {key: [new for of, _, new in rows
                        if of == key and (key, new) in there]
                  for key in dict.fromkeys(key for key, _ in there)}
        named = "; ".join(f"{len(shas)} commit(s) in {Path(key).name}, "
                          f"`{shas[-1][:12]}` the last"
                          for key, shas in picked.items())
        if dropped:
            named += (f"; {len(dropped)} more taken out by hand while the pass "
                      "stood stopped: "
                      + _join([f"`{sha[:12]}`" for sha in dropped]))
        restored: list[str] = []
        try:
            store = _read_json(store_path(self.slice_dir)) or {}
            rec = next(e for e in store.get("entries") or []
                       if e.get("id") == eid).get("left_out") or {}
            before = json.loads(self.specs_git(
                "show", f"{rec['before']}:{rec['path']}"))
            left = json.loads(self.specs_git(
                "show", f"{rec['store']}:{rec['path']}"))
            restored = restore_wrap_up_writes(
                self.slice_dir, before, left, final,
                f"the fixes pass landed its branches ({named})",
                dropped=dropped)
            back = (f"; what the wrap-up wrote to the store is back on "
                    f"{_join(restored)}" if restored else "")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] {eid}: what the wrap-up wrote to the store not "
                     f"brought back ({why})")
            back = "; what the wrap-up wrote to the store could not be brought back"
        key = next(iter(picked))
        sha = picked[key][-1]
        did = (f"landed the wrap-up's branches in the fixes pass: {named} — "
               f"{self._fixes_went(fx, picked)}{back}")
        try:
            self._fixes_rule(eid, did, key, sha, (key, sha) in at.there
                             or sha in fx["repos"][key].get("out", ()))
        except ReportError as e:
            self.log(f"[fixes] {eid} not recorded ({e})")
        ent.update(state="landed", commit=sha, repo=key)
        self.log(f"[fixes] {eid} landed: {named}"
                 + (f"; store writes back on {_join(restored)}" if restored
                    else ""))
