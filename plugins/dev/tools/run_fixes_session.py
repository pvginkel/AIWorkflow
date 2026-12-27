#!/usr/bin/env python3
"""The fixes pass up to its delivery: its branches cut, its session, and what that made read back,
each entry's commits and the cards it asked for; or all of it left out.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import textwrap
from pathlib import Path

import fixes_commits
import fixes_delivery
import fixes_fate
import fixes_shared
import put_aside
from close_out import dispatch_line, verb_usage
from close_out_fixes import fixes_view
from close_out_store import store_path
from loop_basics import _clip, _read_json
from loop_errors import Bailout, FixesLeftOut
from tail_prompts import FIXES_MADE_BLOCK, FIXES_PROMPT, FIXES_SHARED_ROW, WRAP_UP_HOLD_BLOCK


class RunFixesSession:
    """The session of `RunLoop`'s fixes pass."""

    def _fixes_run(self, fx: dict, ctx: dict) -> None:
        """The pass up to its delivery: its repos looked for, the store
        committed, the branches cut, a left-out wrap-up's commits picked, the
        repos set up, the dispatch, the trees settled, the session's card
        requests read and each entry's commits found. A soft failure raises; a
        repo that is gone raises FixesSetupFailed, a stop, before anything else
        is done."""
        label, branch = "[fixes]", self._fixes_branch()
        # 1. Each repo the pass works in, on disk.
        self._fixes_repos_there()
        # 2. The store as the pass found it, committed: what a clean slate
        # takes it back to, and what the session's writes are read against.
        fx["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the fixes pass",
            label=label)
        held = self._held_roots()
        shared = [(root, base) for root, base in self._touched_roots()
                  if self._is_shared(root) and str(root) not in held]
        for root, base in ((self.spec_root, self._base_branch(self.spec_root)),
                           *shared):
            # where an earlier attempt of the pass found it, if one did
            fx["since"].setdefault(str(root), self.git("rev-parse", base,
                                                       root=root))
        made = {str(root): fixes_shared.naming(self, fx, root)
                for root in (self.spec_root, *(root for root, _ in shared))}
        self._save_state()
        before = _read_json(store_path(self.slice_dir)) or {}
        # 3. The branches, cut from each repo's current base, in the repos
        # the slice touched less those the plan holds.
        repos = self._wrap_up_repos(held)
        for root, base in self._unshared_roots():
            ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                       root=root)
        off: list[str] = []
        for root, base in repos:
            cur = self._current_branch(root)
            if cur != base:
                off.append(f"{root.name} is on {cur}, not {base}")
            ctx["watch"][str(root)] = {"root": root,
                                       "expected": base if cur == base else cur,
                                       "dirty": self._worktree_dirty(root)}
        for root, _ in self._unshared_roots():
            ctx["watch"].setdefault(str(root), {
                "root": root, "expected": self._current_branch(root),
                "dirty": self._worktree_dirty(root)})
        dirty = [root.name for root, _ in repos
                 if ctx["watch"][str(root)]["dirty"]]
        if dirty:
            raise FixesLeftOut("uncommitted changes in " + ", ".join(dirty)
                               + " before its dispatch")
        if off:
            raise FixesLeftOut("; ".join(off) + " — another run's branch, "
                               "which the pass does not move")
        pushing = self._push_on()
        for root, base in repos:
            if pushing:
                self._fixes_sync_base(root, base)
                ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                           root=root)
            # one that the clean slate could not undo
            self._fixes_free_branch(root, branch, base)
            sha = self.git("rev-parse", base, root=root)
            fx["repos"][str(root)] = {"branch": branch, "base": base,
                                      "cut": sha, "head": None, "commits": [],
                                      "landed": None, "pushed": False}
            self._save_state()      # first: a repo on it unsaid is nobody's
            self.git("checkout", "-b", branch, sha, root=root)
            self.log(f"{label} {branch} cut in {root.name} from {base} "
                     f"({sha[:12]})")
        # 4. A left-out wrap-up's landing: its commits picked onto the branch.
        for eid, ent in fx["entries"].items():
            if ent["landing"]:
                self._fixes_pick(fx, eid, branch)
        # 5. The dispatch, over every other entry, with the repos set up on
        # what is checked out for it by now.
        ids = [eid for eid, ent in fx["entries"].items() if not ent["landing"]]
        reasons: list[str | None] = []
        if ids:
            self._fixes_setup()
            fx["stage"] = "dispatch"
            self._save_state()
            verdict_path = self.slice_dir / "fixes_result.json"
            round_ = 1 + max((h.get("round") or 1
                              for h in self.state["history"]
                              if h.get("role") == "wrap-up"), default=0)
            try:
                reasons.append(self._dispatch_wrap_up(
                    self._fixes_prompt(repos, shared, made, branch,
                                       verdict_path),
                    verdict_path, fx, label=label, round_=round_, kind="fixes"))
            finally:
                # At a stop too: a commit or an edit after this is not its own.
                for key, info in fx["repos"].items():
                    info["own"] = put_aside.own(self, Path(key), branch,
                                                info["cut"])
                self._save_state()
        # 6. After the session, whatever its outcome: the trees settled, and
        # what it took back read off the store.
        reasons += self._wrap_up_settle(fx, ctx, branch=branch, label=label)
        self._fixes_cards_asked(fx, before, ids)
        found = [r for r in reasons if r]
        if found:
            # the card is what the operator reads of it
            raise FixesLeftOut(". ".join(filter(None, (
                "; ".join(found), put_aside.said(
                    put_aside.untold(self, "fixes")).rstrip(".")))))
        # 7. What each branch carries, what of a shared repo the session
        # reports, and an entry with nothing in either.
        self._fixes_read_commits(fx, branch, _read_json(verdict_path)
                                 if ids else {"commits": []})
        for eid in ids:
            ent = fx["entries"][eid]
            if ent["state"] == "pending" and not self._fixes_entry_commits(fx, eid):
                beside = fixes_shared.unsure(fx, eid)
                ent.update(state="carded", card="driver", reason=(
                    f"{fixes_fate.UNSAID}. {beside}" if beside else
                    "the wrap-up left it with no fix and no card request"))
        self._save_state()
        # 8. The rest is the pass's delivery (fixes_delivery.py).
        fx["stage"] = fixes_delivery.STAGE
        self._save_state()

    def _fixes_prompt(self, repos: list[tuple[Path, str]],
                      shared: list[tuple[Path, str]],
                      made: dict[str, list[list[str]]], branch: str,
                      verdict_path: Path) -> str:
        """FIXES_PROMPT. `made` is, by the root, what in the `shared` repos and
        the spec repo may be of an attempt that a stop ended
        (`fixes_shared.naming`): the session says which is."""
        rows = [f"  - {root} — branch {branch} — check: "
                f"{self._wrap_up_gate_text(root, fixes=True)}"
                for root, _ in repos]
        rows += [FIXES_SHARED_ROW.format(
                     root=root, base=base,
                     check=self._wrap_up_gate_text(root, fixes=True))
                 for root, base in shared]
        stands = [f"  - `{sha[:12]}` in {root}: {subject}"
                  for root, commits in made.items() for sha, subject in commits]
        return FIXES_PROMPT.format(
            slice_name=self.slice_name,
            close_out_line=dispatch_line(self.report_path),
            close_out_verbs=textwrap.indent(
                verb_usage("worklist", "show", "restate", "propose", "note"),
                "  "),
            worklist=textwrap.indent(fixes_view(self.slice_dir, landing=False),
                                     "  "),
            repo_rows="\n".join(rows) or "  (none — the plan holds every code "
                                         "repo this slice touched)",
            diff_block=self._wrap_up_secrets(),
            spec_root=self.spec_root,
            made_block=(FIXES_MADE_BLOCK.format(rows="\n".join(stands))
                        if stands else ""),
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _fixes_cards_asked(self, fx: dict, before: dict,
                           ids: list[str]) -> None:
        """Each entry the session took back — its mark a card request it
        wrote in this pass — carded as the wrap-up's, its reason the first
        line of the section it restated."""
        now = _read_json(store_path(self.slice_dir)) or {}
        was = {e.get("id"): e for e in before.get("entries") or []
               if isinstance(e, dict)}
        for entry in now.get("entries") or []:
            eid = entry.get("id") if isinstance(entry, dict) else None
            if eid not in ids or fx["entries"][eid]["state"] != "pending":
                continue
            mark = entry.get("wrap_up") or {}
            old = was.get(eid) or {}
            if mark.get("outcome") != "card" or mark == old.get("wrap_up"):
                continue
            told = entry.get("restated") or {}
            said = ((told.get("body") or [""])[0]
                    if told and told != old.get("restated")
                    else (mark.get("text") or [""])[0])
            fx["entries"][eid].update(
                state="carded", card="wrap-up",
                reason=_clip("the wrap-up took the fix back"
                             + (f": {said}" if said.strip() else ""), 240))
        self._save_state()

    def _fixes_read_commits(self, fx: dict, branch: str,
                            verdict: dict | None = None) -> None:
        """What each fixes branch carries over its cut, `[sha, subject]` in
        order, and what the pass made in the repos that other sessions share,
        by the `verdict` of a session that ended well
        (`fixes_shared.read_shared`)."""
        for key, info in fx["repos"].items():
            root = Path(key)
            if info.get("shared"):
                continue
            if not self.git("branch", "--list", branch, root=root):
                info["commits"] = []
                continue
            info["head"] = self.git("rev-parse", branch, root=root)
            out = self.git("log", "--reverse", "--format=%H%x1f%s",
                           f"{info['cut']}..{branch}", root=root)
            info["commits"] = [line.split("\x1f", 1) for line in out.splitlines()
                               if "\x1f" in line]
        fixes_shared.read_shared(self, fx, verdict)

    def _fixes_entry_commits(self, fx: dict,
                             eid: str) -> list[tuple[str, str]]:
        """(repo, sha) of each commit the pass made for `eid` — its id in the
        subject, a pick of the left-out wrap-up's not counted — as its repo
        holds it now, the spec repo's last."""
        picked = {old_new[1] for repos in (fx.get("picked") or {}).values()
                  for rows in repos.values() for old_new in rows}
        out = [(key, sha) for key, info in fx["repos"].items()
               for sha, subject in info.get("commits") or []
               if sha not in picked and fixes_commits.names_entry(subject, eid)]
        out += [(str(self.spec_root), sha)
                for sha, subject in fx.get("spec_commits") or []
                if fixes_commits.names_entry(subject, eid)]
        return out

    def _fixes_leave_out(self, fx: dict, ctx: dict, reason: str) -> None:
        """A soft failure — every one of the first wrap-up's: nothing of the
        pass lands. The trees put back and every guarded ref where it stood;
        the fixes branches stay, unmerged, for whoever wants to read them;
        each entry the wrap-up did not take back itself is carded with the
        reason (in the record, `_fixes_record`). This is the way out before
        the pass's delivery, which leaves out what it cannot push itself
        (`fixes_delivery.deliver`). The store is not taken back:
        the wrap-up writes no record in the pass, and its card requests
        stand. Best effort: it cannot be a stop itself."""
        reason = " ".join(str(reason).split()) or "an unknown failure"
        self.log(f"[fixes] nothing of the pass lands: {reason}")
        branch = self._fixes_branch()
        try:
            self._wrap_up_settle(fx, ctx, branch=branch, label="[fixes]")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] the trees could not all be put back ({why})")
        try:
            self._fixes_read_commits(fx, branch)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] its commits could not be read ({why})")
        self.state.setdefault("fixes_left", {}).update(
            {key: info["head"] for key, info in fx["repos"].items()
             if info.get("head")})
        fx["reason"] = reason
        fx["stage"] = "record"
        self._save_state()
