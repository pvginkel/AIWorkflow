#!/usr/bin/env python3
"""A red of Delivery's gate over a selection, measured: its failing tests, or the selection, on
the tree and on that of the suite's last full green, and the close-out entry of a red older than
the commits it gates.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

from close_out_store import find_by_headline
from failed_tests import MAYBE_OLDER, red_tests, rerun_reds, tree_run
from gate_commands import DOC_GATE, ResolvedTarget, _ticked, gate_cmd_key
from loop_errors import Bailout
from red_measurement import FLAKE_LABELS, doc_measurement_text, placed_command, placed_test


class RunDeliveryMeasurement:
    """`RunLoop`'s measurement of a red gate over a selection."""

    # -- a red gate over a selection, measured (AIWF-345) ----------------------

    def _commit_of(self, root: Path, tree: str) -> str | None:
        """A commit of `tree`, the tree of a green in the repo at `root`, for
        a worktree to be added at: the last sweep's own where that is its
        tree, else one on no branch, HEAD its parent. None, logged, where git
        makes none."""
        swept = ((self.state.get("gate_sweep") or {}).get("commits")
                 or {}).get(str(root))
        try:
            if swept and self.git("rev-parse", f"{swept}^{{tree}}",
                                  root=root) == tree:
                return swept
            return self.git("commit-tree", tree, "-p", "HEAD", "-m",
                            f"slice {self.slice_num}: the tree of a full "
                            "green, for a measurement", root=root)
        except Bailout as e:
            self.log("[delivery] the red not measured — no commit of the "
                     f"last green tree {tree[:12]}: "
                     f"{' '.join(e.details.split())[:300]}")
            return None

    def _measure_doc_red(self, ds: dict, gate_log: Path,
                         root: Path | None = None, **gate) -> dict | None:
        """The measurement of the red gate of Delivery's logged in `gate_log`,
        in the repo at `root`, the primary where that is None, before
        its fix round, where what went red is a `test` over a selection; None
        for any other red, which goes to its fix round as it is. `gate` is
        what that gate ran with (`_run_doc_gate`), for its second run.

        It is a red phase gate's (`_measure_red`), with the tree of the
        suite's last full green in the merge base's place, since that is what
        the selection was taken from. The failing tests the gate listed run
        alone, on the tree and on that one, and each is placed by the two
        (`placed_test`). Where they cannot say (`red_tests`, `rerun_reds`), the
        selection runs again on both, over the red gate's paths. On the tree
        that is the gate itself (`_run_doc_gate`), which takes every green it
        had; so it is, too, where every failing test is older than the
        commits, since the gate then still owes its green.

        `older` is a red the last green tree has as well while the gate's
        second run is green: the suite's, not the commits'. Any other is the
        commits', a red that passed once more included.

        Kept in the record's `measurements`: `round`, the `red` command,
        `since`, the run whose full green it is held against, and `base_sha`,
        its tree's commit; `tests`, each with its outcome on `tree` and `base`
        and where it is `placed`, null where they could not be measured
        alone, `full_runs` then saying why; `list`, the file they ran by,
        where the run on the tree measured; `regate` and `base`, the
        command's own outcome on the two trees where it ran again there, and
        `passed`, whether that second gate was green; `logs`, `copied`,
        `older` and the `text` the fix round reads
        (`doc_measurement_text`)."""
        found = ds.get("gate_red") or {}
        cmd = found.get("cmd")
        selection = (ds.get("gate_selection") or {}).get(cmd)
        if not selection or found.get("log") != str(gate_log):
            return None
        sibling = {} if root is None else {"root": root}
        root = Path(root or self.repo_root)
        sha = self._commit_of(root, selection["tree"])
        if sha is None:
            return None
        kept = ds.setdefault("measurements", [])
        r = len(kept) + 1
        argv = cmd.split()
        target = ResolvedTarget(gate_cmd_key(argv)[0], "project", root, argv,
                                root)
        logs = {"gate": str(gate_log)}

        def log_of(what: str) -> Path:
            logs[what] = str(self.slice_dir / (
                f"delivery_measure_{root.name}_r{r}_{what}.log"))
            return Path(logs[what])

        self.log(f"[delivery] the red measured first — `{cmd}` again on the "
                 f"tree and on {sha[:12]}, the tree of its last full green "
                 f"({selection['since']})")
        path, names, why = red_tests(cmd, gate_log)
        on: dict[str, set[str]] = {}
        for where, place in (("tree", "the tree"),
                             ("base", "the last green tree")):
            if why:
                break
            log_path = log_of(f"rerun_{where}")
            if where == "tree":
                with open(log_path, "w") as log_file:
                    outcome = self._base_cmd(cmd, root, "HEAD", log_file,
                                             log_path, path, base="the tree")
            else:
                outcome = self._base_run(DOC_GATE, target, sha, [cmd],
                                         log_path, {cmd: path}).get(cmd)
            reds, why = rerun_reds(cmd, outcome, log_path, names)
            if reds is None:
                why = f"its failing tests alone on {place} {why}"
            else:
                on[where] = reds
        tests = None if why else [
            {"test": name,
             **{w: "red" if name in on[w] else "green" for w in on},
             "placed": placed_test(name in on["tree"], name in on["base"])}
            for name in names]
        placed = placed_command(tests) if tests else None
        if why:
            self.log(f"[delivery] `{cmd}` measured by its selection again: "
                     f"{why}")
        passed, regate, base = False, None, None
        at: dict = {}
        if tests is None or placed == "older":
            passed, regate_log = self._run_doc_gate(
                ds, at=at, **{**gate, **sibling, **self._red_doc_selection(ds)})
            logs["regate"] = str(regate_log)
            regate = "red" if not passed and at["cmd"] == cmd else "green"
        if tests is None:
            base = self._base_run(
                DOC_GATE, target, sha, [cmd], log_of("base"),
                selection=selection,
                tree={cmd: tree_run(cmd, (gate_log, regate_log))}).get(cmd)
        m = {"round": r, "red": cmd, "since": selection["since"],
             "base_sha": sha, "tests": tests,
             **({"full_runs": why} if why else {}),
             "list": str(path) if "tree" in on else None,
             "regate": regate, "base": base, "passed": passed, "logs": logs,
             **({"met": [at["cmd"], str(regate_log), at.get("start", 0)]}
                if regate == "green" and not passed else {}),
             "copied": found.get("copied") or [],
             "older": passed and (placed == "older" or base in MAYBE_OLDER)}
        m["text"] = doc_measurement_text(m, selection)
        kept.append(m)
        self._save_state()
        self.log(f"[delivery] measured: {m['text']}")
        return m

    def _report_older_doc_red(self, m: dict, root: Path | None = None,
                              asked: bool = False) -> None:
        """The close-out entry of a red of Delivery's gate in `root` older
        than the commits it gates (`_measure_doc_red`), as a phase gate's is
        (`_report_older_red`). `asked` where the gate does not go on over it by
        itself: the suite had its red phase, so the operator is asked."""
        repo = Path(root or self.repo_root).name
        suite = f"{repo}/{gate_cmd_key(m['red'].split())[0]}"
        sha, logs = m["base_sha"], m["logs"]
        headline = (f"{suite}'s tests went red before the push and on the tree "
                    "of their last full green alike, and green on the gate's "
                    "second run")
        if find_by_headline(self.slice_dir, "defect", headline):
            self.log(f"[delivery] the close-out report already says {suite}'s "
                     "red is older than the commits — no second entry")
            return
        tests = [t["test"] for t in m["tests"] or ()]
        what = (f"Its failing {'test was' if len(tests) == 1 else 'tests were'}"
                f" {_ticked(tests)}, run alone there" if tests
                else "The same selection of its tests ran there")
        self._report(
            "defect", headline,
            f"The gate before the push went red on `{m['red']}` in {repo}. "
            f"{what}: red on "
            f"{sha}, the tree {m['since']} had the whole suite green on, so "
            "the red is older than the commits the gate was on. The gate then "
            "went green on its second run, on the same tree. "
            + ("The suite had its red phase by then, so whether the slice went "
               "on over it was the operator's to say.\n\n" if asked else
               "No fix round ran, and the slice went on to its push.\n\n")
            +
            f"- the gate's run: {logs['gate']}\n"
            f"- its second run: {logs['regate']}\n"
            "- the run on the last green tree: "
            f"{logs.get('rerun_base') or logs.get('base')}",
            consequence="the suite can go red at random — in a phase gate, a "
                        "full test run or CI — until those tests are deterministic"
                        + ("." if asked else
                           "; this slice went on past it, the gate green on "
                           "its second run."),
            provenance="witnessed — the gate before the push, measurement "
                       f"{m['round']}",
            proposal=f"card: make the tests of {suite} deterministic — red on "
                     f"{sha[:12]}, a tree the whole suite was green on, from "
                     "the runs above",
            labels={**FLAKE_LABELS, "repo": repo})
