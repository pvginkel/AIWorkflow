"""The driver's own gate with only kc's process behind it scripted, what a gate's command
prints in the suites, and a repo's components with the paths they name. Stdlib only.
"""

from pathlib import Path

from testkit_driver import PROJECT, RunLoop
from testkit_loop import ScriptedLoop
from testkit_slice import load_state


def dockerimages_components(cwd):
    cwd = Path(cwd)
    return {"backup-server": cwd / "backup-server" / "src",
            "architecture": cwd, "git-sync": cwd / "git-sync",
            "webhook-relay": cwd / "webhook-relay" / "src"}


ARCH_YAML = "git-sync/architecture.yaml"

# kc's full output past the cap, in bytes the tests can write by hand: a
# 16-byte head, a 32-byte tail (AIWF-131).
SMALL_CAP = {"FULL_OUTPUT_HEAD": 16, "FULL_OUTPUT_TAIL": 32}

FULL_TAIL = "tail-line-abcde\n== 12 passed ==\n"   # 32 bytes

APP_TEST = f"kc project test --project {PROJECT}"

GOLDEN_EXIT = ("Exit: /wt/RecipeImportServerSpecs/golden holds no kept card.",
               "! _pytest.outcomes.Exit: /wt/golden holds no kept card. !")
COVERAGE_BAR = ("FAIL Required test coverage of 80% not reached. Total "
                "coverage: 79.12%", "==== 88 passed in 83.74s ====")


class KcExitLoop(ScriptedLoop):
    """ScriptedLoop running the driver's OWN phase gate and sweep command —
    only the kc process behind them is scripted, by exit code: `gate_rcs` in
    order for the phase gate's every other command (0 once spent),
    `lint_rcs` in order for its `kc project lint` commands (3 once spent: a
    project with no lint to run, so a test that scripts none sees the gate
    it always did), `sweep_rcs` by (component, verb) for the full test run
    (0 when absent)."""

    _run_gate = RunLoop._run_gate
    _run_sweep_cmd = RunLoop._run_sweep_cmd
    _doc_gate_exec = RunLoop._doc_gate_exec

    def __init__(self, slice_dir, script, gate_rcs=(), sweep_rcs=None,
                 lint_rcs=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.gate_rcs = list(gate_rcs)
        self.lint_rcs = list(lint_rcs)
        self.sweep_rcs = dict(sweep_rcs or {})
        self.kc_runs = []    # (argv, cwd, rc)
        # kc_runs' phase-gate rows, sweep apart: its lint commands apart from
        # the rest, and every one of them in the order run
        self.phase_gate_runs = []
        self.phase_lint_runs = []
        self.phase_gate_order = []
        self._sweeping = False

    def _run_gate_sweep(self, targets, heads, only=None):
        self._sweeping = True
        try:
            return super()._run_gate_sweep(targets, heads, only=only)
        finally:
            self._sweeping = False

    def _gate_exec(self, argv, cwd, log_file, env=None):
        lint = argv[:3] == ["kc", "project", "lint"]
        if self._sweeping:
            rc_ = self.sweep_rcs.get((argv[4], argv[2]), 0)
        elif lint:
            rc_ = self.lint_rcs.pop(0) if self.lint_rcs else 3
        else:
            rc_ = self.gate_rcs.pop(0) if self.gate_rcs else 0
        self.kc_runs.append((list(argv), Path(cwd), rc_))
        if not self._sweeping:
            (self.phase_lint_runs if lint
             else self.phase_gate_runs).append(self.kc_runs[-1])
            self.phase_gate_order.append(self.kc_runs[-1])
        log_file.write(f"{' '.join(argv)}: exit {rc_}\n")
        return rc_


def outputs_of(loop, pid="1"):
    return loop.slice_dir / "phases" / f"P{pid}"


def gate_rows(slice_dir):
    return [h for h in load_state(slice_dir)["history"] if h["role"] == "gate"]
