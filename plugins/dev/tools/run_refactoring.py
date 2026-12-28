#!/usr/bin/env python3
"""Refactoring, once the plan's last phase has merged: the refactor check's count of what the
run grew, a split phase per Target that holds a finding, and what the count after them still
finds. refactor_split.py has a split phase's section, refactor_check.py the check.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import held_elsewhere
import project_config
import refactor_check
from close_out_store import ReportError, find_by_headline
from close_out_text import _join
from gate_commands import ROOT_COMPONENT, touched_components
from loop_errors import Bailout
from loop_git import glob_pathspecs
from refactor_split import LEFT_OVER_LABELS, finding_of, finding_record, split_section


class RunRefactoring:
    """What `RunLoop` splits before its full test run."""

    # -- Refactoring -----------------------------------------------------------
    #
    # Once per run, once the plan's last phase has merged and before the
    # full test run, the refactor check (refactor_check.py) counts every
    # file the stage repo's `[refactor]` table holds, and each Target holding
    # a finding gets a split phase, run like any phase and read by the slice
    # review with the rest. Once the split phases have merged the check counts
    # again, and each file it still finds is a decision in the close-out
    # report. The driver acts on findings and the check's own text alone:
    # what is measured, and how a finding is fixed or waived, is the check's.

    def _split_ids(self) -> set[str]:
        """The ids of the split phases the run appended (state.json's
        `refactor`)."""
        rf = self.state.get("refactor")
        phases = rf.get("phases") if isinstance(rf, dict) else None
        return set(phases) if isinstance(phases, dict) else set()

    def _split_step(self) -> bool:
        """Refactoring, at the loop's turn after `_run_phases`: True →
        loop again, split phases appended and not run yet.

        The first time — the plan's last phase merged, no sweep run — the
        check counts (`_refactor_count`), and each Target holding a finding
        gets one phase (`_plan_split`), on state.json's `refactor` first and
        then appended and committed (`_append_split_sections`), so a run
        killed in between appends it on resume. It spends no generation and
        is no `appended_phases` entry. Once every split phase has merged the
        check counts again, once, and every file it finds is entered in the
        close-out report (`_report_left_over`) — never a second split phase.
        With no `[refactor]` table the count finds nothing, and the record
        says it ran, so the run never counts at its tail."""
        rf = self.state.get("refactor")
        if not isinstance(rf, dict):
            rf = {"phases": {}, "left": None}
            self._plan_split(rf, self._refactor_count(
                "after the plan's last phase"))
            self.state["refactor"] = rf
            self._save_state()
        if any(not ph.get("appended") for ph in rf["phases"].values()):
            self._append_split_sections(rf)
            return True
        if rf["phases"] and rf.get("left") is None:
            left = self._refactor_count("after the split phases")
            rf["left"] = [{**finding_record(f), "reported": False}
                          for f in left]
            self._save_state()
            self.log("[refactor] counted again after the split phases: "
                     + (f"{len(left)} finding(s) left, each a decision in "
                        "the close-out report — "
                        + ", ".join(refactor_check.short(f) for f in left)
                        if left else "nothing left"))
        self._report_left_over(rf)
        return False

    def _refactor_bail(self, when: str, e: Exception) -> Bailout:
        """A check that cannot count is a stop, never a pass:
        `protocol_failure`, resumable once the file, the glob, the spec
        repo, the manifest or the image's qlty is fixed, the resume counting
        again. Its details carry the check's fix where it has one, then what
        git, kc or qlty said."""
        output = getattr(e, "output", "")
        fix = getattr(e, "fix", "")
        return Bailout(
            "protocol_failure",
            details=f"the refactor check could not count {when}: {e} — fix "
                    "it, then resume" + (f"\n{fix}" if fix else "")
                    + (f"\n{output}" if output else ""))

    def _refactor_count(self, when: str) -> list[refactor_check.Finding]:
        """The refactor check over the stage repo and its spec pages, by its
        `.aiworkflowrc` as it reads now — the spec repo the slice folder's,
        which the driver commits in."""
        try:
            return refactor_check.check(self.repo_root,
                                        spec_root=self.spec_root)
        except (project_config.ConfigError, refactor_check.CheckError) as e:
            raise self._refactor_bail(when, e) from None

    def _start_count(self) -> tuple[list[refactor_check.Finding], str | None]:
        """The refactor check's count before a run of a plan with no phases,
        which Refactoring plans from a count of its own — at the run's
        preflight and in its dry run: (the findings, None), or ([], what
        stopped it) where the check cannot count, its message, its fix where
        it has one, and then what git, kc or qlty said. Refactoring's
        call (`_refactor_count`)."""
        try:
            return refactor_check.check(self.repo_root,
                                        spec_root=self.spec_root), None
        except (project_config.ConfigError, refactor_check.CheckError) as e:
            output = getattr(e, "output", "")
            fix = getattr(e, "fix", "")
            return [], (str(e) + (f"\n{fix}" if fix else "")
                        + (f"\n{output}" if output else ""))

    def _plan_split(self, rf: dict,
                    findings: list[refactor_check.Finding]) -> None:
        """One split phase per Target holding a finding, put on the record:
        its id the number after the plan's highest, its Target, its
        findings."""
        if not findings:
            return
        groups = self._split_targets(findings)
        fresh = self._fresh_phase_ids(len(groups))
        for pid, (target, mine) in zip(fresh, groups.items(), strict=True):
            rf["phases"][pid] = {"target": target,
                                 "findings": [finding_record(f) for f in mine],
                                 "appended": False}
            self.log(f"[refactor] P{pid}: "
                     f"{refactor_check.phase_title(target, mine)} — "
                     + ", ".join(refactor_check.short(f) for f in mine))

    def _split_targets(self, findings: list[refactor_check.Finding]
                       ) -> dict[str, list[refactor_check.Finding]]:
        """The findings by the Target that fixes them, in the order of each
        Target's first. A spec page's is the spec repo as a plan names it
        (`_spec_target`). A repo file's is the component that takes it, as
        the phase gate maps a diff (`touched_components`, with the
        `[[component_paths]]` of the stage repo's `.aiworkflowrc` as it
        reads now): the first in kc's order where several do, one whose
        files another repo holds left out, since no phase can target it;
        `root` where none does."""
        paths = [f.path for f in findings if f.repo == refactor_check.REPO]
        owned = self._component_paths_listed(paths) if paths else {}
        away = held_elsewhere.outside(self.project_dirs, self.repo_root)
        groups: dict[str, list[refactor_check.Finding]] = {}
        for f in findings:
            if f.repo == refactor_check.SPEC:
                target = self._spec_target()
            else:
                holders, _ = touched_components(
                    self.project_dirs, self.repo_root, f.path, "",
                    owned=owned)
                target = next((c for c in holders if c not in away),
                              ROOT_COMPONENT)
            groups.setdefault(target, []).append(f)
        return groups

    def _component_paths_listed(self, paths: list[str]
                                ) -> dict[str, set[str]]:
        """Each component at the repo root that names its paths in the stage
        repo's `.aiworkflowrc` → which of `paths` those match, as git lists
        the tree's files (`touched_components`' `owned`)."""
        try:
            entries = project_config.load(self.repo_root).component_paths
        except project_config.ConfigError as e:
            raise self._refactor_bail("after the plan's last phase",
                                      e) from None
        root = self.repo_root.resolve()
        owned: dict[str, set[str]] = {}
        for component, globs in entries:
            cwd = self.project_dirs.get(component)
            if cwd is None or Path(cwd).resolve() != root:
                continue
            listed = self.git("ls-files", "-z", "--", *glob_pathspecs(globs),
                              root=self.repo_root)
            owned[component] = set(paths) & set(listed.split("\0"))
        return owned

    def _append_split_sections(self, rf: dict) -> None:
        """Every split phase on record and not yet in the plan, appended to it
        (`_append_phases`)."""
        self._append_phases(
            "split", "the refactor check's findings", rf["phases"],
            lambda pid, ph, *_: split_section(
                pid, ph["target"], [finding_of(d) for d in ph["findings"]]))

    @staticmethod
    def _split_phase_of(rf: dict, finding: refactor_check.Finding
                        ) -> str | None:
        """The split phase whose findings held `finding`'s file; None where
        none did — a file a split made."""
        return next((pid for pid, ph in rf["phases"].items()
                     if any(d.get("repo") == finding.repo
                            and d.get("path") == finding.path
                            for d in ph.get("findings") or ())), None)

    def _report_left_over(self, rf: dict) -> None:
        """Each file the count after the split phases found, entered in the
        close-out report as the check's decision for the operator
        (`refactor_check.left_over`) — each option a `fix now` the fixes
        pass makes. Marked on the record once written, and looked for
        by its headline first, so neither a resume nor a crash between the
        two enters a file twice."""
        for item in rf.get("left") or ():
            if item.get("reported"):
                continue
            finding = finding_of(item)
            decision = refactor_check.left_over(finding)
            headline = decision.headline
            try:
                found = find_by_headline(self.slice_dir, "decision", headline)
            except ReportError as e:
                self.log(f"close-out not searched for {headline!r} ({e})")
                found = None
            if found is None:
                pid = self._split_phase_of(rf, finding)
                phase, record = (
                    (f"the split phase P{pid}", f"P{pid}'s done-record")
                    if pid else
                    ("the split phases " + _join([f"P{p}" for p in
                                                  rf["phases"]]),
                     "their done-records"))
                self._report(
                    "decision", headline,
                    f"After {phase} the count still finds it: "
                    f"{refactor_check.describe(finding)}. The driver counted "
                    "again once the split phases had merged, and appends no "
                    f"second split phase.\n\n{decision.why} Its reason, where "
                    f"it gave one, is in {record} in `plan.md`.",
                    consequence=decision.consequence,
                    provenance="witnessed — the driver's count after the "
                               "split phases, by `.aiworkflowrc`'s "
                               "`[refactor]` table",
                    labels={**LEFT_OVER_LABELS, "repo": self.repo_root.name},
                    options=decision.options,
                    recommend=decision.recommend)
            item["reported"] = True
            self._save_state()
