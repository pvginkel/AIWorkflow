#!/usr/bin/env python3
"""The repos the driver may push where nobody granted a push that deploys.

With auto pilot off Pilot's grants hold back a push that deploys, so the
run-slice session asks the operator before the run starts, by the repos that the
plan names then. A run comes to others on its way: one that a phase commits in
outside its Target, one that a finding's or a red's phase targets, and all of
them where a phase is what switches the pushes on. So a launch without the grant
says so (`--ask-push`), with the repos agreed to, and the driver holds each push
against those (`hold`): before the first one of a repo that nobody was asked
about it stops with the question the start puts (`push_ask`, exit 4).

It is on record in state.json (`push_ask`), and stays there for a resume that
says nothing: a switch that was forgotten may not open what it holds. One whose
brief has the grant by then lifts it (`--no-ask-push`). A run that was launched
with the grant has no such record, and nothing here speaks.

Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

from pathlib import Path

import check_table
import slice_commits
from close_out import _join
from loop_errors import Bailout


def launched(loop) -> None:
    """What this launch says of the grant (`RunLoop.ask_push`), on record: the
    repos agreed to beside those of the launches before it, None for a launch
    that says nothing, False for one that has the grant."""
    said = loop.ask_push
    if said is False:
        loop.state.pop("push_ask", None)
    elif said is not None:
        held = loop.state.setdefault("push_ask", [])
        held += [name for name in dict.fromkeys(said) if name not in held]


def _agreed(loop) -> set[Path]:
    """The repos agreed to, each named as a phase names its Target or by its
    path. One that resolves to nothing is no agreement."""
    out = set()
    for name in loop.state["push_ask"]:
        try:
            out.add(Path(loop._resolve_target(name, held=True).git_root)
                    .resolve())
        except ValueError:
            out.add((loop.repo_root / name).resolve())
    return out


def hold(loop, repos: list[tuple[Path, str]]) -> None:
    """Stop the run before the first push of one of `repos` that the operator
    was not asked about."""
    if "push_ask" not in loop.state or loop._pass_repos is not None \
            or not check_table.config(loop).push_deploys:
        return
    agreed = _agreed(loop)
    new = [(root, base) for root, base in repos if root.resolve() not in agreed]
    if not new:
        return
    names = _join([root.name for root, _ in new])
    asked = sorted(root.name for root in agreed)
    raise Bailout(
        "push_ask", question=True,
        details=f"nobody was asked about a push of {names}, which this slice has "
                "commits in, and no grant covers one that deploys. Agreed to: "
                f"{_join(asked) if asked else 'none'}. The resume names it with "
                "`--ask-push`, or `## Push holds` has it.",
        asks=[{
            "kind": "decision",
            "headline": f"Push this slice's commits in {names}, "
                        + ("which you were not asked about" if asked else
                           "which deploys"),
            "body": "I recommend it: the slice is built, tested and reviewed, and "
                    f"what it needs of {names} is on no stage before that push. "
                    + (f"Before the run started you were asked about "
                       f"{_join(asked)}. The slice came to "
                       f"{'this' if len(new) == 1 else 'these'} on its way. "
                       if asked else "Before the run started there was no push "
                       "to ask you about. ")
                    + _deploys(loop) + "\n\nWhat goes out:\n\n" + "\n".join(
                        _named(loop, root, base) for root, base in new),
            "proposal": f"Push this slice's commits in {names}, and deploy "
                        f"{'them' if len(new) > 1 else 'it'}"}])


def _deploys(loop) -> str:
    """Why such a push counts as one that deploys, and where it says what it
    reaches. By the project's file as it stands: a phase may have switched the
    pushes on."""
    cfg = check_table.config(loop)
    said = ("`.aiworkflowrc` says that a push of this project deploys"
            if cfg.push_deploys_stated else
            "`.aiworkflowrc` does not say whether a push deploys, so it counts "
            "as one that does")
    how = cfg.test_strategy if cfg.test_phase else None
    return f"{said}." + (
        f" What it reaches is in the project's procedure doc, `{how}`."
        if how else "")


def _named(loop, root: Path, base: str) -> str:
    there = f"refs/remotes/origin/{base}"
    made = slice_commits.log(loop, root, f"refs/heads/{base}", *(
        [f"^{there}"] if loop.git_ok("rev-parse", "--verify", "--quiet", there,
                                     root=root) else []))
    return "\n".join([f"- {root.name}: {c.subject}" for c in made[:10]] + (
        [f"- {root.name}: {len(made) - 10} more"] if len(made) > 10 else []))
