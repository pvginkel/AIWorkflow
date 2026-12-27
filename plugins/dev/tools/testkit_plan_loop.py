"""The plan loop with its sessions scripted, and the slice it plans. Stdlib only.
"""

import json
from pathlib import Path

import plan_loop
import testkit_driver  # noqa: F401 — the driver's stubs

PlanLoop = plan_loop.PlanLoop
VERDICTS = plan_loop.VERDICTS

PLAN_HEADER = """\
# Test slice — plan

Slice 099 in one line.

## Requirements / rulings

1. The operator's first requirement, verbatim.

## Ordering constraints

None.
"""

PHASE_BLOCK = """
## Phases

### P1 — First phase

Target: app

Outcome: the thing works.
"""


class ScriptedLoop(PlanLoop):
    """PlanLoop with _spawn replaced by a script of steps.

    A step is `(role, verdict)` or `(role, verdict, effect)`, where `effect`
    is called with the loop and stands in for what the session would have
    written to the slice folder. The scripted spawn writes the verdict file
    like a real session would — the GO gate re-reads it from disk.
    """

    def __init__(self, slice_dir, script, step=None, spec_top="/specs",
                 nudge_effect=None):
        super().__init__(Path(slice_dir), step=step)
        self.script = list(script)
        self.spawned = []   # (role, round, outcome)
        self.prompts = []   # (role, prompt)
        self.nudges = []    # (role, prompt), each a resume of the session
        # What a nudged session does, given the loop: a hand-back fixed, or
        # nothing.
        self.nudge_effect = nudge_effect
        self.git_calls = []  # every git invocation, as its argv tuple
        self.branch = "main"  # what the spec repo is checked out on
        # What `rev-parse --show-toplevel` answers.
        self.spec_top = spec_top

    def _assert_agents(self):
        pass

    def git(self, *args):
        self.git_calls.append(args)
        if args[0] == "status":
            return ""
        if args == ("rev-parse", "--show-toplevel"):
            return self.spec_top
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            return self.branch
        if args[0] == "rev-parse":
            return "sha123"
        return ""

    def git_raw(self, *args):
        # The scripted git answers both, so a subclass's scripted porcelain
        # reaches the real parse.
        return self.git(*args)

    def _spawn(self, role, prompt, verdict_path, round_, kind=None):
        # The real _spawn's preamble, kept in step: the spec tree is shared,
        # and a dispatch onto someone else's branch commits the plan there.
        self._assert_on_base()
        self._assert_current()
        assert self.script, f"unexpected extra spawn: {role} r{round_}"
        step = self.script.pop(0)
        want_role, verdict = step[0], step[1]
        assert role == want_role, (
            f"expected spawn of {want_role}, loop asked for {role} "
            f"r{round_}"
        )
        assert verdict["outcome"] in VERDICTS[role]
        Path(verdict_path).write_text(json.dumps(verdict))
        self.prompts.append((role, prompt))
        self.spawned.append((role, round_, verdict["outcome"]))
        self._session = "sess-test"
        self._record(role, round_, verdict["outcome"],
                     verdict.get("summary", ""), "sess-test", 1)
        if len(step) > 2:
            step[2](self)
        return verdict

    def _nudge(self, prompt, session_id, label, role):
        assert session_id == "sess-test"
        self.nudges.append((role, prompt))
        if self.nudge_effect is not None:
            self.nudge_effect(self)


def make_slice(tmp, phases=False):
    slice_dir = Path(tmp) / "099_test_slice"
    slice_dir.mkdir(parents=True)
    (slice_dir / "slice.md").write_text("# test slice\n")
    (slice_dir / "plan.md").write_text(
        PLAN_HEADER + (PHASE_BLOCK if phases else ""))
    return slice_dir
