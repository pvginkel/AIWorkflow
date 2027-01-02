#!/usr/bin/env python3
"""The doc phase, after the wrap-up and before the push: its runs, one more for what merges after
the last, which phases each is handed, and the doc-writer's round on a branch of its own.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import over_a_stop
import put_aside
import run_tail
from close_out import dispatch_line
from close_out_text import _join
from loop_basics import _read_json
from loop_errors import Bailout
from plan_digest import build_slice_digest
from plan_phases import parse_plan
from plugin_install import TOOLS_DIR
from tail_prompts import DOC_AGAIN_BLOCK, DOC_OPENING, DOC_OPENING_AGAIN, DOC_PHASE_PROMPT


class RunDocs:
    """The doc phase as `RunLoop` runs it."""

    def _doc_phase(self) -> None:
        """The doc phase, after the wrap-up and before the push: one writer,
        diff-based over the whole slice, on a branch of its own
        (`phase/<NNN>-docs`), which the driver then merges into the base,
        locally (`_land_doc_branch`). The docs have no gate and no push of
        their own: what gates and pushes the slice after them carries them. A
        doc edit in another code repo of the slice is on the base checked out
        there, and goes out the same way. A project that runs no doc phase
        passes through.

        It runs again for every phase that merges after its first run, one for
        a finding of Acceptance's or one the operator added: a run of its
        own (`_next_doc_run`), handed those phases' diff and, as context, the
        commits its earlier runs made. A phase that made no commit is owed
        none (`_undocumented`).

        `doc_phase` is the run it is in: `writer`, then `landing`, then
        `done`. A resume enters the stage on record, a writer's session that
        was interrupted reattached to its branch, before a phase the stop
        added runs (`_finish_interrupted`)."""
        if not self.cfg.doc_phase:
            self.log(f"doc phase disabled in {self.cfg.path.name} — skipped")
            self._docs_switched_off()
            return
        ds = self._doc_run()
        if ds["stage"] == "done":
            return
        self.state["run_phase"] = "docs"
        self._save_state()
        doc_plan_doc = self.cfg.doc_plan
        if not doc_plan_doc:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} runs the doc phase but names no "
                        "`doc_phase.plan` — it has no procedure doc to "
                        "execute")
        base = self._base_branch(self.repo_root)
        root = self.repo_root
        branch = self._doc_branch()

        if ds["stage"] == "writer":
            ruled = self._ruled_docs(ds)
            reattach = self._to_finish("doc-writer")
            if (ruled or reattach) and self.git("branch", "--list", branch,
                                                root=root):
                self.git("checkout", branch, root=root)
            else:
                self._leave_doc_branch()
                over_a_stop.clear(self)
                self.git("checkout", "-b", branch, base, root=root)
                ruled = None
            if ruled:
                self.log(f"[doc-phase] r{ds['run']} was over when the run "
                         "stopped — not dispatched again")
            verdict, session = ruled or self._doc_round(
                ds, reattach, doc_plan_doc, branch, base)
            # Before a question stops the run: what it committed on another
            # repo's base stands there, whoever writes the docs after it.
            self._credit_docs(ds, verdict)
            self._handle_executor_terminals(verdict, None)
            del ds["own"]
            ds.update(stage="landing", session=session,
                      ended_on=self._docs_ended_on(root, branch, base))
            self._save_state()

        self._land_docs(ds)

    def _ruled_docs(self, ds: dict) -> tuple[dict, str | None] | None:
        """The verdict and session of the doc-writer's round of the run `ds`
        where its history row says that it was over, and the driver was killed
        before it took down what the round had left (`own`). Its pages are on
        the doc branch and it reported them: nobody need write them again."""
        done = next((row for row in reversed(self.state["history"])
                     if row.get("role") == "doc-writer"), None)
        if ds.get("own", {}) is not None or done is None \
                or done.get("round") != ds["run"] \
                or self._pending_reattach("doc-writer", None):
            return None
        verdict = _read_json(self._doc_verdict_path(ds["run"]))
        return ((verdict, done.get("session")) if (verdict or {}).get(
            "outcome") == "done" else None)     # a question wants its answer

    def _doc_round(self, ds: dict, reattach: bool, doc_plan_doc: str,
                   branch: str, base: str) -> tuple[dict, str | None]:
        """The doc-writer's round on its branch, taken up again where a stop
        interrupted it (`reattach`): its verdict and session."""
        root = self.repo_root
        if not reattach:
            ds["phases"] = self._undocumented(ds)
        diff_rows = self._write_doc_diffs(ds)
        origin_lines = self._doc_origin_lines(branch)
        n = ds["run"]
        verdict_path = self._doc_verdict_path(n)
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        # The code repos the writer has to leave as it found them, clean
        # and on their base (`_settle_doc_siblings`): one that was not
        # both before it started is not its doing, a shared one is every
        # session's, and the primary stands on the doc branch. Looked at
        # as each session starts, since a phase that ran after the last
        # one's may have brought a repo in; one that is taken up again
        # keeps its own.
        if not reattach or "watched" not in ds:
            ds["watched"] = [
                str(repo) for repo, at in self._touched_roots()
                if not self._is_shared(repo)
                and self._current_branch(repo) == at
                and not self._worktree_dirty(repo)]
        # The spec repo's HEAD at the first dispatch: AIWF-249, the writer
        # edits the spec repo on its base branch in the shared tree, so
        # its spec check runs over its own files against the tree as the
        # writer found it.
        if "spec_base" not in ds:
            ds["spec_base"] = self.git("rev-parse", "HEAD",
                                       root=self.spec_root)
        self._save_state()
        # Rendered before the writer starts, so a run that stalls in the
        # doc phase leaves a report that can be read.
        self._render_report()
        self._progress_start(
            "docs", n, run_tail.label("docs", n),
            why="Follows " + ", ".join(f"P{pid}" for pid in ds["phases"]))
        since = self.git("rev-parse", branch, root=root)
        before = (ds.get("own") or {}).get("commits") or []
        try:
            # What the round leaves is known as it ends, at a stop too,
            # and not while it runs (put_aside.py).
            ds["own"] = None
            self._save_state()
            verdict, session = self._spawn(
                "doc-writer",
                DOC_PHASE_PROMPT.format(
                    opening=(DOC_OPENING_AGAIN if ds["earlier"]
                             else DOC_OPENING).format(
                        slice_name=self.slice_name),
                    doc_plan_doc=doc_plan_doc,
                    again=self._doc_again(ds),
                    diff_rows="\n".join(diff_rows) or "  (no merged phase on record)",
                    slice_dir=self.slice_dir, plan_path=self.plan_path,
                    close_out_line=dispatch_line(self.report_path),
                    starts_line=self._starts_line(),
                    branch=branch, root=root, base_branch=base,
                    origin_lines=origin_lines,
                    spec_root=self.spec_root,
                    spec_check=TOOLS_DIR / "spec_check.py",
                    spec_base=ds["spec_base"], verdict_path=verdict_path)
                + build_slice_digest(plan_text),
                self.repo_root, verdict_path, None, n, agent="doc-writer",
                display="doc-phase",
            )
            verdict = self._ensure_committed(None, "doc-writer", session,
                                             root, verdict, verdict_path)
        finally:
            ds["own"] = put_aside.own(self, root, branch, since,
                                      before if reattach else ())
            self._save_state()
        return verdict, session

    def _docs_switched_off(self) -> None:
        """What a run of the docs that a stop cut short leaves, in a project
        that switched the phase off meanwhile. Docs whose writer was over
        land. Of a writer's round nothing is taken up, and since none will
        write its pages again they are put aside with whatever else is on the
        branch; the primary repo goes back to its base, which is what is gated
        and pushed."""
        ds = self.state.get("doc_phase") or {}
        if ds.get("stage") == "landing":
            self._land_docs(ds)
        elif ds.get("stage") == "writer":
            if self._pending_reattach("doc-writer", None):
                self._drop_reattach()
            if (ds.get("own") or {}).get("commits"):
                ds["own"] = None
            self._leave_doc_branch()

    def _doc_branch(self) -> str:
        return f"phase/{self.slice_num}-docs"

    def _doc_run(self) -> dict:
        """The run of the doc phase to be in: the one on record, the next one
        where that is over and a phase merged since, or the slice's first."""
        ds = self.state.get("doc_phase")
        if isinstance(ds, dict):
            if ds["stage"] != "done" or not self._undocumented(ds):
                return ds
            ds = self._next_doc_run(ds)
        else:
            ds = {"run": 1, "stage": "writer", "session": None,
                  "phases": [], "rounds": 0, "commits": [], "earlier": []}
        self.state["doc_phase"] = ds
        self._save_state()
        return ds

    @staticmethod
    def _next_doc_run(ds: dict) -> dict:
        """The run after `ds`, which is over and joins `earlier`: its number,
        the phases it was handed, the count of the run's own rounds it was
        handed the commits of (`rounds`) and the commits it made."""
        done = {key: ds[key] for key in ("run", "phases", "rounds", "commits")}
        return {"run": ds["run"] + 1, "stage": "writer", "session": None,
                "phases": [], "rounds": 0, "commits": [],
                "earlier": [*ds["earlier"], done]}

    def _undocumented(self, ds: dict) -> list[str]:
        """The merged phases no earlier run of the doc phase was handed, in
        the order they merged, nor `ds` where it is over. After the first
        run, a phase that made no commit is not one of them: it landed
        nothing, and its `Review:` file gained no line."""
        over = [*ds["earlier"], *([ds] if ds["stage"] == "done" else [])]
        handed = {pid for run in over for pid in run["phases"]}
        return [pid for pid, ps in self.state["phases"].items()
                if ps.get("status") == "merged" and pid not in handed
                and not (over and ps.get("landed")
                         and ps["landed"].get("base")
                         == ps["landed"].get("head")
                         and not self._ledger_gained(pid, ps))]

    def _ledger_gained(self, phase_id: str, ps: dict) -> bool:
        """Whether merged phase `phase_id` made a commit outside its Target:
        one its writer reported, or one its `Review:` file names now and did
        not when the phase began, a line that names more than
        one among them. Read off the record and the file alone, no commit
        looked up (`_outside_commits`): the loop asks at every pass."""
        if ps.get("outside_commits"):
            return True
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            return False
        phase = next((p for p in phases if p.id == phase_id), None)
        listed = self._review_set_now(phase) if phase else None
        pairs, ambiguous = listed or ([], [])
        return bool(set(pairs) - self._review_set_start(ps)
                    or set(ambiguous) - self._review_set_ambiguous_start(ps))

    def _doc_verdict_path(self, run: int) -> Path:
        """Where the doc-writer of run `run` writes its verdict."""
        return self.slice_dir / (
            "doc_phase_result" + (f"_r{run}" if run > 1 else "") + ".json")

    def _doc_again(self, ds: dict) -> str:
        """DOC_PHASE_PROMPT's `{again}`: empty in the slice's first run of
        the doc phase; in a later one, which phases it is for and the commits
        the runs before it made."""
        if not ds["earlier"]:
            return ""
        rows = []
        for run in ds["earlier"]:
            for made in run["commits"]:
                subject = self.git("log", "-1", "--format=%s", made["sha"],
                                   root=Path(made["repo"]), check=False)
                rows.append(f"  - {made['repo']}: {made['sha'][:12]} {subject}"
                            .rstrip())
        return DOC_AGAIN_BLOCK.format(
            phases=_join([f"P{pid}" for pid in ds["phases"]]),
            rows="\n".join(rows) or "  (no commit on record)")
