#!/usr/bin/env python3
"""What a code-writer hands back beside its commits: the `question`, `action` or `blocked` that
stops the run, its handover to the test-fixer, the commits it made anywhere but on its
branch, and the tests it names for a gate that runs a selection.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import json
from datetime import datetime
from pathlib import Path

import by_hand
from failed_tests import named_tests_problem
from gate_commands import ResolvedTarget
from loop_basics import _read_json
from loop_errors import Bailout
from named_commits import _commit_entry
from role_verdicts import handover_problem
from run_questions import question_renders, run_action_ask, writer_question_ask


class RunHandover:
    """What `RunLoop` takes from a code-writer's verdict."""

    def _handle_executor_terminals(self, verdict: dict,
                                   phase_id: str) -> None:
        """`question` and a code-writer's `action` are the operator's
        (exit 4); `blocked` is an error the orchestrator diagnoses (exit 3).
        Anything else proceeds. The doc-writer has no `action` (VERDICTS)."""
        outcome = verdict["outcome"]
        if outcome in ("question", "action"):
            # The resume re-dispatches a writer at the phase's stage, the
            # ruling or the paste-back in the plan's requirements/rulings.
            # The renders it lists go with its document (AIWF-167); the doc
            # phase's writer, with no phase, attaches none.
            renders: list[str] = []
            if phase_id:
                renders, dropped = question_renders(
                    self.slice_dir, phase_id, verdict.get("renders"))
                for why in dropped:
                    self.log(f"[P{phase_id}] a render the {outcome} lists "
                             f"is not attached — {why}")
                if renders:
                    self.log(f"[P{phase_id}] the {outcome} attaches "
                             f"{len(renders)} render(s): {', '.join(renders)}")
            if outcome == "action":
                raise Bailout("run_action", phase=phase_id, question=True,
                              details=verdict.get("summary", ""),
                              asks=[run_action_ask(verdict, "code-writer",
                                                   phase_id, renders)],
                              attach=renders)
            raise Bailout("operator_question", phase=phase_id, question=True,
                          details=verdict.get("summary", ""),
                          asks=[writer_question_ask(verdict, phase_id,
                                                    renders)],
                          attach=renders)
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", phase=phase_id,
                          details=verdict.get("summary", ""))

    def _keep_handover(self, phase_id: str, ps: dict, r: int,
                       verdict: dict) -> None:
        """Code-writer round `r`'s handover, kept on the phase for the
        test-fixer as `handovers[<r>]` (`handover_text`): None where its
        verdict carries none, or one off-shape (`handover_problem`), which
        is logged — a verdict is never refused for it."""
        given = verdict.get("handover")
        problem = ("its verdict carries none" if given is None
                   else handover_problem(given))
        kept = ps.setdefault("handovers", {})
        if problem:
            self.log(f"[P{phase_id}] code-writer round {r} gave no handover the "
                     f"test-fixer can read — {problem}")
            kept[str(r)] = None
        else:
            kept[str(r)] = {
                "changed": [{"behaviour": c["behaviour"],
                             "plan_line": c["plan_line"]}
                            for c in given.get("changed") or ()],
                "breaks": [{"test": b["test"], "behaviour": b["behaviour"]}
                           for b in given.get("breaks") or ()]}
        self._save_state()

    def _keep_outside(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, branch: str,
                      last: dict | None = None) -> None:
        """The commits that the phase's code-writer rounds say they made anywhere
        but on its branch (`commits`, AIWF-342), added to the phase's
        `outside_commits`, each once: `{repo, sha}`, the repo by its own
        checkout and the sha in full. No range of the driver's holds one: slice
        004 of RecipeImportServer's P3 targeted the backend and moved a golden
        card in the spec repo too, and the reviewer had it from the done-record
        alone. They are the `last` round's, whose verdict that is, and those of
        each round before it that a stop kept from being read (`outside_read`),
        off its verdict on disk.

        One that is on the branch after all is in the phase's range. One the
        driver cannot diff is kept as the verdict has it, for a row that says
        why (`_outside_commits`). One made before the phase began is another
        session's, named by mistake: in a shared repo it would send out all
        that stands there."""
        for r in range(ps.get("outside_read", 0) + 1,
                       ps["executor_rounds"] + 1):
            verdict = last if last and r == ps["executor_rounds"] else \
                _read_json(outputs / f"executor_result_r{r}.json")
            given = verdict.get("commits") if isinstance(verdict, dict) \
                else None
            for entry in given if isinstance(given, list) else \
                    [] if given is None else [given]:
                self._keep_one_outside(phase_id, ps, r, entry, target, branch)
        ps["outside_read"] = ps["executor_rounds"]
        self._save_state()

    def _keep_one_outside(self, phase_id: str, ps: dict, r: int, entry: object,
                          target: ResolvedTarget, branch: str) -> None:
        """`_keep_outside` for one `entry` of round `r`'s verdict. Its repo is
        one of the run's from here on (`_touch`), and where it cannot be the
        operator is told, since nothing of the run pushes it."""
        who = f"[P{phase_id}] code-writer round {r}"
        resolved = self._reported_commit(entry)
        left = None
        if not isinstance(resolved, str):
            top, _, sha = resolved
            root = Path(top)
            if root.resolve() in (Path(target.work_root).resolve(),
                                  Path(target.git_root).resolve()):
                if self._work_is_in(branch, sha, target.work_root):
                    return
                root = target.git_root
            entry = {"repo": str(root), "sha": sha}
            if self._older_than_phase(phase_id, root, sha):
                self.log(f"{who} names {root} {sha[:12]} as its own, which was "
                         "made before the phase began: another session's, and "
                         "left out")
                return
            left = self._touch(phase_id, root, sha)
        kept = ps.setdefault("outside_commits", [])
        if entry in kept:
            return
        kept.append(entry)
        self.log(f"{who} made a commit outside the phase's Target: " + (
                     f"{entry['repo']} {entry['sha']}"
                     if _commit_entry(entry) else json.dumps(entry)[:120])
                 + (f" — {resolved}" if isinstance(resolved, str) else "")
                 + (f" — nothing pushes it: {left}" if left else ""))
        if left:
            self._report(
                "Outstanding actions",
                f"Take P{phase_id}'s commit {entry['sha'][:12]} in "
                f"{Path(entry['repo']).name} out by hand",
                f"The code-writer of P{phase_id} committed "
                f"`{entry['sha'][:12]}` in {entry['repo']}, outside the "
                "phase's Target, and the run does not push it: "
                f"{left}.\n\n{by_hand.in_run(self, Path(entry['repo']))}",
                consequence="what the slice needs of it is on no origin, and "
                            "on no stage.",
                provenance=f"witnessed — P{phase_id}, code-writer round {r}")

    def _older_than_phase(self, phase_id: str, root: Path, sha: str) -> bool:
        """Whether the commit was made before the phase's first round began."""
        began = next((row["started_at"] for row in self.state["history"]
                      if row.get("phase") == phase_id
                      and row.get("started_at")), None)
        made = self.git("log", "-1", "--format=%ct", sha, root=root,
                        check=False)
        return bool(began and made.isdigit()) and int(made) < int(
            datetime.fromisoformat(began).timestamp())

    def _keep_named_tests(self, phase_id: str, ps: dict, r: int,
                          verdict: dict, work: Path) -> None:
        """The tests code-writer round `r`'s verdict names (`tests`), added to
        the phase's `named_tests`, each once and in the order first named, for
        the gates of a repo that has them select (`_write_selection`). A
        `tests` off-shape (`named_tests_problem`) is logged and adds none — a
        verdict is never refused for it. Read in no other repo."""
        given = verdict.get("tests")
        if given is None or not self._gate_selects(work):
            return
        problem = named_tests_problem(given)
        if problem:
            self.log(f"[P{phase_id}] code-writer round {r} named no tests the "
                     f"gate can take — its verdict's `tests`: {problem}")
            return
        if given:
            ps["named_tests"] = list(dict.fromkeys(
                [*(ps.get("named_tests") or ()),
                 *(name.rstrip() for name in given)]))
            self._save_state()
