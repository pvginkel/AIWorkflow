#!/usr/bin/env python3
"""How preflight answers. A check that did not pass stops it as data (Failure): the check, the
fact it found, the fix that makes it pass, and what a command it ran said. Read on stderr they are
one message, the fact before the fix, from which a new repo self-onboards; with `--json` they are
fields of the one object on stdout. A pass is silent but for its notes, a line each or, under
`--json`, the object's `notes`.
"""

import sys
from pathlib import Path

# The project contract, for the pointer in every failure message. Resolved from
# this file's location (<plugin>/tools/preflight_answer.py), not the cwd.
CONTRACT_DOC = Path(__file__).resolve().parents[1] / "docs" / "project-contract.md"

# The fix for a `.aiworkflowrc` that does not load.
CONFIG_FIX = (f"Write `.aiworkflowrc` at the repo root as said, or correct it; "
              f"the full project contract is {CONTRACT_DOC}.")


class Failure(SystemExit):
    """A check that did not pass, as data. `check` names it as the profiles
    do (`PROFILES`; a pointer by its key, `git_repo` and `slice` for the repo
    and `--slice` themselves); `fact` is what it found; `fix` what makes it
    pass, with the exact line or command where there is one; `output` what a
    command it ran said, verbatim. Exits with `code`: 1 the project's to fix,
    2 the environment's."""

    def __init__(self, code: int, check: str, fact: str, fix: str,
                 output: str = ""):
        super().__init__(code)
        self.check = check
        self.fact = fact.strip()
        self.fix = fix.strip()
        self.output = output.rstrip("\n")

    def text(self) -> str:
        """The failure as one message: the fact, the fix, the output."""
        return "\n".join(part for part in (self.fact, self.fix, self.output)
                         if part)

    def data(self) -> dict:
        return {"code": self.code, "check": self.check, "fact": self.fact,
                "fix": self.fix, "output": self.output}


# Under --json, main collects the notes here and prints them in its one
# object; None prints each note as its line when it is made, and a failure's
# message on stderr when it is raised.
NOTES: list[dict] | None = None


def fail(code: int, check: str, fact: str, fix: str, output: str = ""):
    """Stop at a check that failed (Failure): its message on stderr at once,
    or, under --json, the object main prints."""
    failure = Failure(code, check, fact, fix, output)
    if NOTES is None:
        sys.stderr.write(failure.text() + "\n")
    raise failure


def note(check: str, text: str, warning: bool = True) -> None:
    """A note on a pass: its line on stdout, `warning:` first where it is
    one, or, under --json, an entry of the object's `notes`."""
    if NOTES is None:
        print(f"warning: {text}" if warning else text)
    else:
        NOTES.append({"check": check, "note": text})


class Refusal(Exception):
    """A repo the sync will not sync: the exit code, fact, fix and output to
    `fail` with — or, in a repo planning does not block on, `summary`, the
    refusal on one line (the fact's first unless the refusal gives its own),
    for the note made instead."""

    def __init__(self, code: int, fact: str, fix: str, output: str = "",
                 summary: str | None = None):
        super().__init__(fact)
        self.code = code
        self.fact = fact
        self.fix = fix
        self.output = output
        self.summary = summary or fact.splitlines()[0]
