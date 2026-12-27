#!/usr/bin/env python3
"""What became of an entry's fix, by the commits made for it (fixes_commits.py), in the words of its
record and of the card it comes back as.

One of the modules of the fixes pass's delivery (fixes_delivery.py), each of which takes the
`RunLoop` it works for as `loop`. Stdlib only.
"""

from pathlib import Path
from typing import NamedTuple

import delivery_record
from close_out_text import _join
from fixes_commits import _pushes, names_entry


class Fate(NamedTuple):
    """What became of the commits made for an entry, each (repo, sha)."""
    landed: list[tuple[str, str]]   # on origin, or on the base for good
    left: list[tuple[str, str]]
    gone: list[tuple[str, str]]
    undone: list[tuple[str, str]]   # there, and its change taken back
    there: list[tuple[str, str]]    # origin's own, which had the same change


def fate(fx: dict, eid: str) -> Fate:
    """An entry's, the picks of a left-out wrap-up not counted: those are the
    landing's (`picks`)."""
    picks = {pair[1] for repos in (fx.get("picked") or {}).values()
             for rows in repos.values() for pair in rows}
    return _fate(fx, lambda key, sha, subject: sha not in picks
                 and names_entry(subject, eid))


def picks(fx: dict, eid: str) -> Fate:
    """That of the commits a left-out wrap-up's landing picked."""
    held = {(key, pair[1]) for key, rows in
            ((fx.get("picked") or {}).get(eid) or {}).items() for pair in rows}
    return _fate(fx, lambda key, sha, subject: (key, sha) in held)


def _fate(fx: dict, mine) -> Fate:
    def rows(parts, undone=False):
        return list(dict.fromkeys(
            (key, sha) for key, info in fx["repos"].items()
            for part in parts(info) for sha, subject in info.get(part) or ()
            if mine(key, sha, subject)
            and (sha in info.get("undone", ())) is undone))
    def commits(info):
        return ["commits"] if info.get("landed") else []
    return Fate(rows(commits),
                rows(lambda i: ["left"] if i.get("landed")
                     else ["commits", "left"]),
                rows(lambda i: ["gone"]),
                rows(lambda i: ["commits", "left"], undone=True),
                list(dict.fromkeys(
                    (key, by) for key, info in fx["repos"].items()
                    for sha, subject, by in info.get("there") or ()
                    if mine(key, sha, subject))))


def why_carded(loop, fx: dict, at: Fate, spec: list[tuple[str, str]] = (),
               back: list[tuple[str, str]] = (), beside: str = "") -> str:
    """Why an entry did not land, or landed in part, with where each commit
    made for it is, `spec` those in the spec repo and `back` those of them whose
    change is there no more, and what `unsure` says of others `beside` them:
    nobody looks for a fix that the card does not name."""
    def named(rows, how) -> list[str]:
        return [f"{_shas(shas)} in {Path(key).name}, {how(key)}"
                for key, shas in _by_repo(rows)]

    out = [*named(at.landed, lambda key: went(loop, fx, key)),
           *named(at.there, lambda key: "a commit of origin's that has the same "
                                        "change"),
           *(named(spec, lambda key: "pushed with the spec repo")
             if not loop.state.get("spec_unpushed") else ())]
    part = at.left or at.gone or at.undone or back
    said = [("only a part of it is on origin, " if part else
             "what is known of it is on origin, ") + "; ".join(out)] \
        if out else []
    if spec and loop.state.get("spec_unpushed"):
        said += [part + " and not on its origin yet"
                 for part in named(spec, lambda key: "committed there")]
    if at.left:
        said.append(fx.get("reason") or "its repo's push did not happen")
    elif not (any(at) or spec or back):
        said.append(fx.get("reason") or UNSAID)
    for key, shas in _by_repo(at.left):
        info, name = fx["repos"][key], Path(key).name
        one = len(shas) == 1
        said.append(
            f"{_shas(shas)} {'stays' if one else 'stay'} on {info['base']} in "
            f"{name}, where other work stands on it, and "
            f"{'goes' if one else 'go'} out with the next push there"
            if stands(info) else
            f"{_shas(shas)} {'is' if one else 'are'} on the branch "
            f"`{kept_on(info)}` in {name}")
    said += [f"{_shas(shas)} {'was' if len(shas) == 1 else 'were'} taken out by "
             f"hand in {Path(key).name}, while the pass stood stopped"
             for key, shas in _by_repo(at.gone)]
    said += [f"what `{sha[:12]}` changed in {Path(key).name} was taken back by "
             f"`{fx['repos'][key]['undone'][sha][:12]}`, and is not in what is "
             "there" for key, sha in at.undone]
    said += [f"what `{sha[:12]}` changed in {Path(key).name} was taken back "
             "since, and is not in what is there" for key, sha in back]
    said += [beside] if beside else []
    return ". ".join(part[0].upper() + part[1:] if n else part
                     for n, part in enumerate(said))


# Why nothing is known to be an entry's fix, where its session did not say.
UNSAID = "the wrap-up's verdict does not say which commits it made"


def _by_repo(at: list[tuple[str, str]]) -> list[tuple[str, list[str]]]:
    return [(key, [sha for held, sha in at if held == key])
            for key in dict.fromkeys(key for key, _ in at)]


def _shas(shas: list[str]) -> str:
    return _join([f"`{sha[:12]}`" for sha in dict.fromkeys(shas)])


def kept_on(info: dict) -> str:
    """The branch that keeps what a repo has of the pass and did not go out."""
    return info.get("kept_on") or info["branch"]


def stands(info: dict) -> bool:
    """Whether what a repo has of the pass stays on its base though it is left
    out: sessions share it, or somebody's commit came to stand on it there."""
    return bool(info.get("shared") or info.get("stands"))


def gated(loop, fx: dict, key: str) -> str:
    """What the pass's gate over a repo came to, as the record of a fix says
    it: its last green run, with what that passed over."""
    primary = str(loop.repo_root)
    rows = [row for row in loop.state["history"]
            if row.get("role") == "delivery-gate" and row["outcome"] == "green"
            and row["round"] > fx.get("gates_before", row["round"])
            and row.get("repo", primary) == key]
    if not rows:
        return "no gate of the fixes pass ran on it"
    over = [f"`{cmd}`" for cmd in rows[-1].get("older") or ()]
    return ("the fixes pass's gate green over it"
            + (f" but for {_join(over)}, whose red is not the fixes'"
               if over else "")
            + f" (delivery_gate_r{rows[-1]['round']}.log)")


def went(loop, fx: dict, key: str) -> str:
    """How the pass's last push of a repo ended, for the record of a fix."""
    row = next((row for row in reversed(_pushes(loop, fx))
                if row["repo"] == key and row["pushed"]), None)
    if row is None:
        return ("pushed by another hand" if fx["repos"][key].get("out")
                else "not pushed")
    return ("pushed by another hand, " if "by" in row else "pushed, ") + {
        delivery_record.ALL: "its build and its rollout followed to their end",
        delivery_record.PUSHED: "with no command that follows what it starts",
        delivery_record.FAILED: "its build green and its rollout failed",
        delivery_record.ACCEPTED: "its build red, and gone on over at the operator's "
                           "word",
        delivery_record.RED: "its build red",
    }.get(row["outcome"], "and not followed to the end of its build")
