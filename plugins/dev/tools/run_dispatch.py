#!/usr/bin/env python3
"""What a phase's dispatches carry beside their prompt: where the phase's tree is, what the
driver's gate will run, the digest of the plan and of what earlier phases changed, and the
lines at the tail, on the close-out report, the skills, the change-discipline doc and the
line limit. The prompts are run_prompts.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
from pathlib import Path

import project_config
import slice_commits
from close_out import dispatch_line
from gate_commands import NOTHING_RAN_HINT, SELECTION_HINT, SPEC_CHECK_HINT, ResolvedTarget, _ticked
from plan_digest import build_phase_digest, records_without_summary, slice_intent
from plan_phases import phase_scope
from plugin_install import resolve_skills
from run_prompts import CLOSE_OUT_LINE, LIMIT_LINE, PHILOSOPHY_LINE, skill_line, skills_named


class RunDispatch:
    """What `RunLoop` tells the roles of a phase."""

    def _executor_where(self, target: ResolvedTarget) -> str:
        """The clause locating the phase's working tree when it is not the
        invoking repo's: a sibling path or a sibling repo's component, or a
        shared repo's worktree — the session itself spawns in the invoking
        repo, so the prompt must carry the pointer. The invoking repo named
        by its own path is no sibling. The worktree's clause names the shared
        checkout too: the plan lives there, on its base, and the worktree's
        own copy of the slice tree is not the plan."""
        work, root = target.work_root, target.git_root
        if work != root:
            base = self._base_branch(root)
            return (f" in the worktree {work} — a linked checkout of {root}; "
                    f"{root}'s own tree stays on {base}, and the plan is "
                    f"edited there, never under {work}/slices")
        if Path(root).resolve() == self.repo_root.resolve():
            return ""
        return f" in the sibling repo {root}"

    def _pointers(self, target: ResolvedTarget, phase_id: str) -> str:
        """What every executor dispatch carries at its tail: the close-out
        report's path and tool, the project's change-discipline doc, plus the
        gate waiver, the project's line limit and the skills the phase names
        where they apply."""
        return (self._gate_waived_note(target) + self._philosophy_line()
                + self._limit_line() + self._skill_line(phase_id)
                + self._close_out_line())

    def _close_out_line(self, *, relabel: bool = False) -> str:
        """CLOSE_OUT_LINE, for the roles of a phase, saying so where the
        wrap-up is over; `relabel` offers that verb too — the reviewer's
        (AIWF-106: PilotApp slice 008's P15 reviewer could only note that a
        closed entry's labels were wrong, and the note left it closed)."""
        return CLOSE_OUT_LINE.format(dispatch_line=dispatch_line(
            self.report_path, relabel=relabel,
            wrapped=bool((self.state.get("wrap_up") or {}).get("outcome"))))

    def _skill_line(self, phase_id: str) -> str:
        """The skills the phase's executor, fix rounds and reviewer are
        pointed at (SKILL_LINE): those named in the phase's own section of
        the plan and in the plan's text outside every phase (phase_scope),
        read from the plan as it stands at this dispatch — a round may have
        edited it. Logged per dispatch that carries it."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            return ""
        skills = resolve_skills(phase_scope(plan_text, phase_id))
        if skills:
            self.log(f"[P{phase_id}] {skills_named(skills)}")
        return skill_line(skills, "this phase")

    def _phase_digest(self, phase_id: str) -> str:
        """The writer's orientation for this round (build_phase_digest): the
        plan and verification.json as they stand, slice.md's intent
        paragraph, and what earlier phases changed — one `--stat` per merged
        phase over that phase's own landed range in its own repo, never the
        base branch since the slice began (in parallel lanes that range
        carries the other lanes' merges). The spec repo's `slices/` tree is
        held out, so the driver's own run record and every other slice's
        folder stay out of it. A merged phase with no range on record
        contributes nothing here — those are reported in the doc phase's
        rows, not the digest. An earlier record the digest could not
        summarise gets a log line, so a run whose writers wrote records
        off-shape says so (`records_without_summary`). A commit outside its
        Target has a `--stat` too, and so has each one that stands for a range
        a rewrite put off the record (`slice_commits.made`)."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        for pid in records_without_summary(plan_text, phase_id):
            self.log(f"[P{phase_id}] digest: P{pid}'s done-record has no "
                     "'Later phases:' block — carried whole")
        try:
            intent = slice_intent((self.slice_dir / "slice.md").read_text())
        except OSError:
            intent = ""
        try:
            criteria = json.loads(
                self.verification_path.read_text()).get("items", [])
        except (OSError, ValueError, AttributeError):
            criteria = []
        touched: list[tuple[str, str]] = []
        for at in slice_commits.made(self):
            pathspec = self._bookkeeping_pathspec(at.root)
            stat = self.git("diff", "--stat=100", f"{at.base}..{at.head}",
                            *(["--", *pathspec] if pathspec else []),
                            root=at.root, check=False)
            if stat:
                touched.append((f"P{at.phase} in {at.root}", stat))
        return build_phase_digest(plan_text, phase_id, intent, criteria,
                                  touched)

    def _philosophy_line(self) -> str:
        """The run profile requires the doc, so the empty case is only a loop
        driven past a preflight that never checked for it."""
        if not self.cfg.design_philosophy:
            return ""
        return PHILOSOPHY_LINE.format(philosophy=self.cfg.design_philosophy)

    def _limit_line(self) -> str:
        """LIMIT_LINE with the stage repo's `[refactor]` limit, read from its
        `.aiworkflowrc` at this dispatch — empty where it sets no table, or
        where the file does not load: guidance is never a stop, and Refactoring
        bails on a file it cannot read."""
        try:
            table = project_config.load(self.repo_root).refactor
        except project_config.ConfigError:
            return ""
        return LIMIT_LINE.format(max_lines=table.max_lines) if table else ""

    def _gate_hint(self, target: ResolvedTarget, merge_base: str) -> str:
        """`_gate_commands_hint`, and where the repo's phase gates run a
        selection of its tests, what that asks of the writer
        (SELECTION_HINT)."""
        hint = self._gate_commands_hint(target, merge_base)
        if target.gate_argv is not None \
                and self._gate_selects(target.work_root):
            hint += f". {SELECTION_HINT}"
        return hint

    def _gate_commands_hint(self, target: ResolvedTarget,
                            merge_base: str) -> str:
        """What the driver's gate will run once the code-writer's round hands
        back, as its dispatch names it — so the writer knows which tests to
        run, while the gate itself is the driver's. kc's verbs are
        cwd-bound: the commands run from the phase's working tree, a shared
        repo's worktree where it has one. A component Target's gate, `root`
        included, takes in every other component the phase's diff touches
        (AIWF-91, AIWF-154), each linted beside its test (AIWF-105). A
        spec-repo phase's gate opens with the spec check against
        `merge_base`, the review's base as the dispatch re-took it
        (AIWF-104), and is that check alone where the phase's tree has no
        manifest (AIWF-68); a sibling repo with none has no gate the driver
        runs. A phase on the invoking repo of a project that names a
        migration check is told the gate closes with it where the phase
        adds a migration (AIWF-140)."""
        work = target.work_root
        check = self._spec_check_argv(target, merge_base)
        spec = (SPEC_CHECK_HINT.format(argv=" ".join(check))
                if check is not None else "")
        first = f"{spec}, then " if spec else ""
        globs = self._migration_paths(target)
        last = (f"; and last, where the phase's diff adds a file under "
                f"{_ticked(globs)}, the project's migration check "
                f"`{self.cfg.migration_check}` from {work}, red on any exit "
                "but 0" if globs and self.cfg.migration_check else "")
        where = "" if work == self.repo_root else f" from {work}"
        if self._is_root(target) and self._apps_of(target).several:
            return (f": {first}`kc project test --project root`{where}, and "
                    "those of the root app's other components, the ones with "
                    "no colon in their names or `root` before it, `--project "
                    "<c>`, when that runs nothing (exit 3); `kc project lint "
                    "--project root`, and theirs in the same way when that "
                    "runs nothing; and both, `--project <c>`, for every other "
                    f"component the phase's diff touches{last}. "
                    f"{NOTHING_RAN_HINT}")
        if self._is_root(target):
            return (f": {first}`kc project test --project root`{where}, and "
                    "every other component's own, `--project <c>`, when that "
                    "runs nothing (exit 3); `kc project lint --project root`, "
                    "and bare `kc project lint`, every component once, when "
                    "that runs nothing; and both, `--project <c>`, for every "
                    "other component the phase's diff touches, but nothing "
                    f"twice{last}. {NOTHING_RAN_HINT}")
        if target.kind == "project":
            return (f": {first}`kc project test --project {target.name}` and "
                    f"`kc project lint --project {target.name}`{where}, and "
                    "both for every other component the phase's diff "
                    f"touches{last}. {NOTHING_RAN_HINT}")
        if target.gate_argv:
            return (f": {first}`kc project test` and `kc project lint` from "
                    f"{work}{last}")
        if spec:
            return (f": {spec}; and `kc project test` and `kc project lint` "
                    f"from {work} after it, once this phase adds "
                    "`.kubecoder/project.yaml`")
        return (f" — but {work} has no kc manifest, so the driver runs no "
                "gate there: test per that repo's own conventions; if this "
                "phase adds `.kubecoder/project.yaml`, the driver's gate is "
                f"`kc project test` and `kc project lint` from {work}")
