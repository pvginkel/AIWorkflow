#!/usr/bin/env python3
"""What the refactor check finds, as preflight acts on it. `refactor_check.check` counts what in the
repo and its spec repo owes a refactor, by the `[refactor]` table as the sync left it, and nothing
is counted here.

Under plan a finding fails the check (exit 1), the fix `/dev:refactor`, or a plain commit where all
it finds is one or two functions over the complexity bar (`refactor_fix`); under run it is one
`warning:` line, since a planned slice runs as planned and the run fixes what is over the bars
before it ends. A check that cannot count fails both profiles; no table, nothing.
"""

from pathlib import Path

import project_config
import refactor_check
from preflight_answer import CONFIG_FIX, CONTRACT_DOC, fail, note

# The most functions over the complexity bar that a plain commit splits. A
# slice of its own and its run cost more than cutting one or two functions.
PLAIN_COMMIT_FUNCTIONS = 2


def refactor_fix(findings: list[refactor_check.Finding]) -> str:
    """The fix a refusal to plan names for `findings`: a plain commit where
    they are at most PLAIN_COMMIT_FUNCTIONS functions over the complexity
    bar and nothing else, `/dev:refactor`, the ad hoc run, for anything
    more."""
    if (len(findings) <= PLAIN_COMMIT_FUNCTIONS
            and all(f.kind == refactor_check.FUNCTION_COMPLEXITY
                    for f in findings)):
        what = "the function" if len(findings) == 1 else "the two functions"
        return (f"Split {what} in a plain commit with the repo's gate green "
                "(`kc project lint` and `kc project test`), then plan the "
                "slice again.")
    return ("Run `/dev:refactor`, the ad hoc refactoring run that fixes "
            "them, then plan the slice again.")


def check_refactor(root: Path, planning: bool) -> None:
    """Act on what `refactor_check.check` finds in the repo and its spec
    repo, by the `[refactor]` table as the sync left it. Nothing here counts:
    a new kind of finding comes in there and changes nothing here, its fix
    `/dev:refactor`.

    Under plan a finding fails the check (exit 1). A run fixes what it
    grows; this is the catch-all for what grew outside one, and its fix is
    `refactor_fix`'s. Under run (`planning` false) it is one `warning:` line:
    a planned slice runs as planned, and the run's own refactoring fixes what
    is over the bars before it ends.
    A check that cannot count — a glob git refuses, a spec repo that is not
    there, a config the sync broke, a manifest kc cannot list, a qlty not on
    the PATH or that cannot run — fails under both, never a silent pass, with
    the check's own fix where it has one. No table is no finding, and nothing
    to say."""
    try:
        findings = refactor_check.check(root)
    except refactor_check.CheckError as e:
        fail(1, "refactor", str(e),
             e.fix or "Correct `.aiworkflowrc`'s `[refactor]` table, or the "
             "spec repo it counts in, as said: a check that cannot count does "
             f"not pass (the project contract: {CONTRACT_DOC}).",
             e.output)
    except project_config.ConfigError as e:
        fail(1, "refactor", str(e), CONFIG_FIX)
    if not findings:
        return
    if planning:
        fail(1, "refactor",
             "The refactor check finds what is over the bars of "
             "`.aiworkflowrc`'s `[refactor]` table, and no slice is planned "
             "while it does — a run fixes what it grows, and planning refuses "
             "what grew outside one:\n"
             + "\n".join(f"- {refactor_check.describe(f)}" for f in findings),
             refactor_fix(findings))
    counts: dict[str, int] = {}
    for finding in findings:
        noun = refactor_check.KINDS[finding.kind].noun.format(bar=finding.bar)
        counts[noun] = counts.get(noun, 0) + 1
    found = "; ".join(f"{noun[0].lower()}{noun[1:]}: {count}"
                      for noun, count in counts.items())
    note("refactor",
         f"the `[refactor]` table's check finds {found} — the run goes on as "
         f"planned, and its refactoring fixes them before it ends")
