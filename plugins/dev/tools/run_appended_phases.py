#!/usr/bin/env python3
"""The phases that join the plan while the slice runs: the ids and the heads of those the driver
appends, their sections put in the plan, and the generations of those an acceptance round adds.

Each generation has a higher bar. The first appends only work that the plan owes and no phase
delivered, the second only blocking work, and a third stops the run for the operator.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Callable

import red_run
from driver_config import GENERATION_CAP
from loop_errors import Bailout
from plan_phases import (
    Phase,
    append_phase_sections,
    parse_plan,
    phase_ids_after,
    phase_section_text,
)
from plugin_install import resolve_skills
from tail_prompts import GENERATION_BARS, GENERATION_RIDER, GENERATION_RIDER_DELIVERED


class RunAppendedPhases:
    """What `RunLoop`'s plan gains in the run."""

    def _fresh_phase_ids(self, n: int) -> list[str]:
        """`n` ids for phases the driver appends: the numbers after the
        plan's highest, none of them one it put on record already."""
        try:
            phases = parse_plan(self.plan_path.read_text())[0]
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        fixes = (self.state.get("review") or {}).get("fix_phases") or {}
        return phase_ids_after(phases, {*fixes, *self._split_ids(),
                                        *red_run.phases(self.state)}, n)

    def _append_phases(self, kind: str, why: str, records: dict,
                       section: Callable[[str, dict, str, list[Phase]], str]
                       ) -> bool:
        """Every phase of the driver's own in `records` ({its id: its record})
        not yet `appended`, put after the plan's last phase section and before
        whatever section follows it, then committed in the spec repo on its
        base: True where there was one. `section` writes one from its id, its
        record, the plan's text and its phases; `kind` and `why` are the
        commit's words, `append <kind> phases P9 for <why>`. The record comes
        first, so a run killed in between appends the section on resume."""
        pending = [(pid, rec) for pid, rec in records.items()
                   if isinstance(rec, dict) and not rec.get("appended")]
        if not pending:
            return False
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        phases = parse_plan(text)[0]
        present = {p.id for p in phases}
        sections = [section(pid, rec, text, phases)
                    for pid, rec in pending if pid not in present]
        if sections:
            self.plan_path.write_text(append_phase_sections(text, sections))
            self._assert_spec_on_base()
            self.specs_git("add", str(self.plan_path))
            ids = ", ".join(f"P{pid}" for pid, _ in pending)
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: append {kind} phases "
                           f"{ids} for {why}")
            self.log(f"appended {kind} phase(s) {ids} to the plan")
            self._push_spec()
        for _, rec in pending:
            rec["appended"] = True
        self._save_state()
        return True

    def _phase_head(self, pid: str, title: str, target: str, plan_text: str,
                    phases: list[Phase]) -> tuple[list[str], list[str]]:
        """The head of a phase the driver appends on a Target the slice may
        have worked in already: its heading, its Target, and the `Never
        print:` and `Review:` lines of the slice's phases there; and the
        skills those phases name."""
        mine = [p for p in phases
                if (self.state["phases"].get(p.id) or {}).get("target")
                == target]
        never = list(dict.fromkeys(path for p in mine
                                   for path in p.never_print or []))
        ledger = next((p.review for p in mine if p.review), None)
        lines = [f"### P{pid} — {title}", "", f"Target: {target}"]
        if ledger:
            lines.append(f"Review: {ledger}")
        if never:
            lines.append("Never print: " + ", ".join(never))
        return lines, [name for name, _ in resolve_skills("\n".join(
            phase_section_text(plan_text, p.id) for p in mine))]

    def _generation_bar(self, pushes: bool) -> str:
        """The bar for the NEXT append generation; exhausting it is the
        caller's bail. `pushes` says that the acceptance session makes the
        slice's push, which then carries the residue it fixes."""
        bar = GENERATION_BARS[min(self.state["generation"], GENERATION_CAP)
                              + 1].format(cap=GENERATION_CAP)
        rider = GENERATION_RIDER if pushes else GENERATION_RIDER_DELIVERED
        return f"{bar}\n\n{rider}"

    def _spend_generation(self, source: str) -> None:
        """An acceptance round appended phases for what it found: spend a
        generation, or bail to the operator when a third one is pending."""
        self.state["generation"] += 1
        self._save_state()
        if self.state["generation"] > GENERATION_CAP:
            raise Bailout(
                "generation_exhausted", question=True,
                details=f"{source} appended more work after "
                        f"{GENERATION_CAP} follow-up generations — decide "
                        "what of it still runs in this slice (edit the plan, "
                        "then resume) and what goes in the close-out report.")
        self.log(f"follow-up generation {self.state['generation']} "
                 f"({source} appended phases)")

    def _has_unfinished_phase(self) -> bool:
        phases = self._load_plan()
        return any(not p.done for p in phases)
