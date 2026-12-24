#!/usr/bin/env python3
"""What the slice's pushes took out, which the hold asks nothing about again.

The hold (owed.py) asks before a push about what that push would carry. A run
pushes more than once: a finding of the test phase is a phase of its own, and
its commit goes out behind the first ones. By then what an entry describes is
on origin, the hold having let it through, and `Fix it first` is advice that
comes too late. So the driver keeps which entries were live when the hold last
passed (`owed_passed` in state.json), and, once a push of the slice's is out,
takes them for let out (`let_out`), each with how many notes it had: an
amendment since makes it another fact, and a note that an unpushed commit
holds it is about the next push.

An entry of the test phase's session holds no push at all: it is written on
what is deployed, and comes to the operator as written.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import re
from pathlib import Path

# How the test phase's session signs an entry: its role, or its step's name.
TESTER_RE = re.compile(r"(the )?(test[- ](agent|phase)|acceptance)\b", re.I)


def _origins(base: str) -> str:
    return f"refs/remotes/origin/{base}"


def _tip(loop, root: Path, base: str) -> str:
    return loop.git("rev-parse", "--verify", "--quiet", _origins(base),
                    root=root, check=False)


def _pushes(loop) -> int:
    """How many of the driver's pushes went out, by Delivery's record."""
    record = loop.state.get("delivery")
    return sum(bool(row.get("pushed"))
               for rnd in (record or {}).get("rounds") or ()
               for row in rnd["pushes"])


def passed(loop, entries: list[dict]) -> None:
    """The hold passes: what a push from here on takes out is every live entry
    of `entries`, the report's, on record with where the code stands, by which
    a push of another hand's than the driver's is known."""
    ahead = {}
    for root, base in loop._touched_roots():
        head = loop.git("rev-parse", base, root=root)
        if not loop._is_shared(root) and _tip(loop, root, base) != head:
            ahead[str(root)] = [base, _tip(loop, root, base), head]
    loop.state["owed_passed"] = {
        "pushes": _pushes(loop), "ahead": ahead,
        "notes": {entry["id"]: len(entry["notes"]) for entry in entries
                  if not entry.get("strike")}}
    loop._save_state()


def _on_origin(loop, root: Path, base: str, tip: str, head: str) -> bool:
    """Whether origin holds any commit of `tip..head`, as it stood or as a
    rebase made it: the test phase's session rebases before it pushes."""
    if not _tip(loop, root, base):
        return False
    if loop.git_ok("merge-base", "--is-ancestor", head, _origins(base),
                   root=root):
        return True
    return any(line.startswith("-") for line in loop.git(
        "cherry", _origins(base), head, *([tip] if tip else []), root=root,
        check=False).splitlines())


def look(loop) -> None:
    """What went out since the hold last passed: the driver's push, by
    Delivery's record, or the session's, or a person's, by origin."""
    stood = loop.state.get("owed_passed")
    if not stood or not (_pushes(loop) > stood["pushes"] or any(
            _on_origin(loop, Path(key), *at)
            for key, at in stood["ahead"].items())):
        return
    loop.state.setdefault("let_out", {}).update(stood["notes"])
    del loop.state["owed_passed"]
    loop._save_state()


def holds(loop, entry: dict) -> bool:
    """Whether the entry is about a push still to come."""
    if TESTER_RE.match(entry.get("by") or entry.get("author") or ""):
        return False
    notes = (loop.state.get("let_out") or {}).get(entry["id"])
    return notes is None or raised(entry, notes)


def raised(entry: dict, notes: int) -> bool:
    """Whether what was written on the entry since it had `notes` notes says
    something new of what it holds up."""
    return any(note.get("history") == "amend"
               or (note.get("unsettled") == "push" and not note.get("history"))
               for note in entry["notes"][notes:])
