#!/usr/bin/env python3
"""What is not on origin yet, left out: each commit kept on a branch, and the pass gone on with what
is out.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path

import delivery_push
import delivery_record
import delivery_repos
import delivery_rollouts
import put_aside
import slice_commits
from fixes_commits import _hold_to, _in, _pushes, _read, _upstream, names_entry
from fixes_fate import kept_on
from loop_errors import Bailout


def _let_go(loop, fx: dict) -> None:
    """What is not on origin off the pass, each commit kept on a branch and on
    record as `left`. A repo with nothing out has its own branch for that, and
    is the pass's no longer. One with something out goes on with that: what
    came behind it has a branch beside (`put_aside.name_tip`), and the pass's
    goes back to what origin has. Where a push went out or did not and origin
    cannot be asked, nobody can say what is left, so the pass stops."""
    _settle_pushes(loop, fx)
    _read(loop, fx)
    for key, info in list(loop._pass_repos.items()):
        root = Path(key)
        rest = [row for row in info["commits"] if row[0] not in info["out"]]
        if not rest and (info.get("shared") or not delivery_repos._ahead(
                loop, root, info["base"])):
            continue
        if not info.get("shared"):
            _keep_rest(loop, fx, key, info, rest)
        held = info.get("left", [])
        info["left"] = held + [row for row in rest if row not in held]
        info["commits"] = [row for row in info["commits"] if row not in rest]
        if not info["out"] or _seen_through(loop, fx, key, info):
            delivery_record._record(loop)["unsettled"].pop(key, None)
        _unask(loop, fx, key, rest)
        loop._save_state()      # before the branch lets go of them
        if info["out"] and not info.get("shared"):
            to, line = _upstream(loop, root, info), info["branch"]
            loop.git(*(("reset", "--hard", to)
                       if loop._current_branch(root) == line else
                       ("branch", "-f", line, to)), root=root)
        loop.log(f"[fixes] {len(rest)} commit(s) in {root.name} left out"
                 + ("" if info.get("shared") else f", on {kept_on(info)}"))
    _hold_to(loop, fx)


def _settle_pushes(loop, fx: dict) -> None:
    """Whether each push that a stop fell behind went out, asked of origin and
    on its record."""
    for row in _pushes(loop, fx):
        if row["outcome"] is not None or row["pushed"]:
            continue
        out = delivery_push._on_origin(loop, Path(row["repo"]), row)
        if out is None:
            raise Bailout(
                "blocked",
                details=f"nobody can say whether the push of "
                        f"{row['commit'][:12]} in {row['repo']} went out: "
                        "origin could not be reached. What is not on origin "
                        "is left out once it can. Take the pass up then.")
        row["pushed"] = out
        if not out:
            delivery_rollouts._ended(loop, row, delivery_record.NOT_PUSHED)


def _keep_rest(loop, fx: dict, key: str, info: dict,
               rest: list[list[str]]) -> None:
    """The branch that keeps `rest`, the commits of a repo that are not on
    origin, named on the record: the pass's own where nothing of it is out,
    else one beside."""
    root = Path(key)
    if loop._current_branch(root) == info["branch"]:
        put_aside.tree(loop, "fixes", root)
    if not info["out"]:
        loop.state.setdefault("fixes_left", {})[key] = info["tip"]
        return
    info["kept_on"] = put_aside.name_tip(
        loop, "fixes", root, [sha for sha, _ in rest], info["tip"])
    # a fix has its card, and a test-fixer's commit its question
    mine = slice_commits.same(loop, root, _reported(loop, root),
                              [sha for sha, _ in rest])
    if theirs := [sha for sha, said in rest if sha not in mine
                  and not any(names_entry(said, eid)
                              for eid in fx["entries"])]:
        put_aside.keep(loop, "fixes", root, theirs, info["tip"])


def _unask(loop, fx: dict, key: str, rest: list[list[str]]) -> None:
    """Each push whose red build was to be made again by an empty commit that
    is among `rest`: that build is asked about anew."""
    anew = [row["commit"] for row in _pushes(loop, fx) if row["repo"] == key
            and row.get("again") in [sha for sha, _ in rest]]
    for row in _pushes(loop, fx):
        if row["repo"] == key and row["commit"] in anew:
            for mark in ("again", "asked", "asks", "stop"):
                row.pop(mark, None)


def _reported(loop, root: Path) -> set[str]:
    """The commits in `root` that test-fixers reported, and those by which the
    driver had a build made again."""
    out = {row["again"] for rnd in delivery_record._rounds(loop)
           for row in rnd["pushes"] if row.get("again")
           and row["repo"] == str(root)}
    for rec in loop.state.get("base_dispatches") or ():
        if isinstance(rec, dict) and rec.get("role") == "test-fixer":
            for entry in rec.get("commits") or ():
                at = loop._reported_commit(entry)
                if not isinstance(at, str) and Path(
                        at[0]).resolve() == Path(root).resolve():
                    out.add(at[2])
    return out


def _seen_through(loop, fx: dict, key: str, info: dict) -> bool:
    """Whether the last push of what a repo has out came to its end."""
    row = next((row for row in reversed(_pushes(loop, fx))
                if row["repo"] == key and row["pushed"]), None)
    return row is not None and row["outcome"] in delivery_record.SETTLED \
        and _in(loop, Path(key), info["out"][-1], row["commit"])
