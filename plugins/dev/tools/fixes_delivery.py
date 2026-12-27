#!/usr/bin/env python3
"""The fixes pass's delivery (${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md § The
fixes pass): what the operator ruled `fix now`, committed on branches of the
pass's own, gated, checked, pushed and followed to the end of its build and its
rollout, by the steps of a round of Delivery's (the modules `delivery_*.py`).

**The fixes stand on their branch, and no base has them before origin does.** A
stop can stand for days, and other work goes on in the same checkouts: on the
base, what a check held or the operator refused would go out with the next
slice. So the gate, the project's checks and the push all work on the branch,
and what is pushed is its commit, to the branch of origin's that the base
follows. At a stop each repo is on its base, but for one with a test-fixer's
round open, where no other run works (`RunLoop._assert_own_checkouts`). What
somebody commits on the branch meanwhile is the pass's. What they commit on the
base is not: it stays there, and they are told so (`_tell_beside`).

The run is over by then, so the round has no phase a red could go to and no
session that looks at the stage after it. Two rules take their place:

- **What is not on origin yet can be left out.** A red that is the fixes' and
  that the test-fixer does not settle, a gate past its time twice, an origin the
  driver cannot take in: a branch keeps what did not go out, and its entries
  come back as cards (`FixesLeftOut`). Nobody is asked. What is out is followed
  to its end all the same.
- **What only the operator can rule on stops the pass** (exit 4, a document): a
  check of the project's that holds the push, an entry owed before it, a push
  that needs their word and has none, a red build and a failed rollout. So does
  an error outside the code (exit 3), a push that is refused or a command that
  cannot tell. The pass's own command takes it up where it stood: with nothing
  it tries again, with `--go-on` it goes on over the red build or the failed
  rollout, and with `--leave-out` it ends, what is not on origin left out.

What became of an entry is read off origin, commit by commit (`_read`): of two
fixes in one repo, or of one fix in two, each half is recorded as it is. **A fix
is where its change is**, whatever the commits are called
(`slice_commits.stands`).

`RunLoop._pass_repos` holds the repos with commits of the pass's while it
delivers, and the driver's methods take those for the run's. Everything is on
record in state.json's `fixes`, each round in `delivery`, before it is acted on.
Everything here takes the `RunLoop` it works for as `loop`, and reaches the
driver through its methods alone (loop_errors.py says why). Stdlib only.
"""

import contextlib
import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import check_table
import delivery_checks
import delivery_commands
import delivery_gate
import delivery_push
import delivery_record
import delivery_red_build
import delivery_repos
import delivery_road
import delivery_rollouts
import delivery_rounds
import delivery_turns
import let_out
import over_a_stop
import owed
import push_ask
import put_aside
import red_run
import slice_commits
from close_out_edits import strike_entry
from close_out_store import ReportError, _read_store, find_by_headline
from close_out_text import _join
from loop_errors import Bailout, FixesLeftOut
from project_command import tail as _tail
from slice_commits import LIKELY, SURE, Commit, match

# The stage of `fixes` the round is in, and the operator's two answers that the
# pass's command carries (`RunLoop.fixes_answer`).
STAGE = "delivery"
GO_ON, LEAVE_OUT = "go-on", "leave-out"
# The stops `--go-on` goes on over, each about a push that is out.
RED, ROLLOUT = "delivery_red", "rollout_failed"
GONE_OVER = (RED, ROLLOUT)
# How a round of the pass's ends beside Delivery's own ways (delivery_record.py):
# what was not on origin left out.
LEFT = "left_out"


# -- the pass's commits, and what became of each (slice_commits.py) ------------

@contextlib.contextmanager
def _scoped(loop, fx: dict):
    """The driver's methods held to the repos the pass has commits in."""
    _hold_to(loop, fx)
    try:
        yield
    finally:
        loop._pass_repos = None


def _hold_to(loop, fx: dict) -> None:
    loop._pass_repos = {key: info for key, info in fx["repos"].items()
                        if info["commits"]}


def names_entry(subject: str, eid: str) -> bool:
    """Whether a commit's subject names close-out entry `eid` as a whole
    token — `B3:`, `(B3)`, `B3,` name B3; `B30` and `AB3` do not. The
    wrap-up's commits carry their entry's id in the subject. A revert names
    what it takes back, and is no fix of it."""
    return not (subject or "").startswith('Revert "') and re.search(
        rf"(?<![A-Za-z0-9]){re.escape(eid)}(?![A-Za-z0-9])",
        subject or "") is not None


def _in(loop, root: Path, sha: str, *refs: str) -> bool:
    """Whether any of `refs` that is there holds the commit."""
    return any(loop.git_ok("merge-base", "--is-ancestor", sha, ref, root=root)
               for ref in refs)


def _origins(loop, root: Path, info: dict) -> str | None:
    """Origin's branch of the base as the last fetch left it, None where the
    project does not push or origin has none."""
    ref = f"refs/remotes/origin/{info['base']}"
    return ref if loop._push_on() and loop.git_ok(
        "rev-parse", "--verify", "--quiet", ref, root=root) else None


def _upstream(loop, root: Path, info: dict) -> str:
    """The commit the pass's own stand on in `root`: the last one their branch
    shares with origin, or, in a project that does not push, the one the branch
    was cut from."""
    cut, there = info["cut"], _origins(loop, root, info)
    if info.get("shared") or there is None:
        return cut
    fork = loop.git("merge-base", there, loop._line(root, info["base"]),
                    root=root, check=False)
    return fork if fork and _in(loop, root, cut, fork) else cut


def _read(loop, fx: dict) -> None:
    """Where the pass stands in each repo, on record before anything is done:
    `commits`, its own under the shas they have now, with what the test-fixer,
    the driver or a person added on its branch; `out`, those of them that
    origin has, whoever pushed them; `gone`, those that somebody took out by
    hand; `there`, those whose change origin had by a commit of its own, which
    is named; `undone`, by which commit each that is there no more in effect was
    taken back; `without`, the commit they stand on; and `tip`, the branch's.
    One that was left out (`left`) and that somebody pushed since is the pass's
    again. What a test-fixer's open round made is not on record before the
    driver ruled on it, since it can take that back.

    A commit that a rewrite left under another sha is known by who made it and
    when (slice_commits.py), and on the pass's own part of the branch by its
    subject too. One that is there under no name is looked for by its change
    (`_change_of`)."""
    fixing = [] if fx.get("reason") else _fixing(loop)
    for key, info in fx["repos"].items():
        root = Path(key)
        there = _origins(loop, root, info)
        origins = slice_commits.log(loop, root, f"{info['cut']}..{there}") if there else []
        branch = info.get("branch") or info["base"]
        tip = loop.git("rev-parse", "--verify", "--quiet",
                       f"refs/heads/{branch}", root=root, check=False)
        if not tip and there is None:       # landed for good, and deleted
            tip = loop.git("rev-parse", info["base"], root=root)
        # the pass's own part: what the branch holds of origin's is not its
        made = slice_commits.log(loop, root, f"{info['cut']}..{tip}", *(
            [f"^{there}"] if there else [])) if tip else []
        known = [(sha, said, part) for part in ("commits", "gone", "left")
                 for sha, said in info.get(part, ())]
        was = {part: [c for sha, _, of in known if of == part
                      for c in slice_commits.log(loop, root, "-1", sha)]
               for part in ("commits", "gone", "left")}
        pushed = match([c for part in was.values() for c in part], origins,
                       SURE)
        here = _found(was, pushed, made, bool(info.get("shared")))
        rebased = info.pop("rebased", False)
        found: dict[str, list] = {"commits": [], "gone": [], "left": [],
                                  "there": info.get("there", [])}
        for sha, said, part in known:
            now = pushed.get(sha) or here.get(sha)
            if now is None and part == "commits":
                now = _change_of(loop, fx, root, info, (sha, said), tip, there,
                                 made, {**pushed, **here}, rebased)
            if isinstance(now, str):
                found["there"].append([sha, said, now])
                continue
            if now is None:
                found["left" if part == "left" else "gone"].append([sha, said])
                continue
            found["commits"].append([now.sha, _subject(fx, said, now.subject)])
            for repos in fx["picked"].values():
                for pair in repos.get(key) or ():
                    pair[1] = now.sha if pair[1] == sha else pair[1]
        info.update(found, tip=tip or None)
        # a branch that keeps what was left out is the pass's no longer
        if tip and not info.get("shared") and key not in fixing and (
                info["commits"] or not info["left"]):
            own = slice_commits.log(loop, root, f"{_upstream(loop, root, info)}..{tip}")
            twice = match(own, origins, SURE)
            info["commits"] += [
                [c.sha, c.subject] for c in own if c.sha not in twice
                and c.sha not in {sha for sha, _ in info["commits"]}]
        out = [sha for sha, _ in info["commits"]
               if there and _in(loop, root, sha, there)]
        info["out"] = list(dict.fromkeys(out))
        info["pushed"] = bool(out) and len(out) == len(info["commits"])
        info["undone"] = {
            row[0]: by for row in info["commits"]
            if (at := there if row[0] in out else tip)
            and (by := _taken_back(loop, fx, root, row, at,
                                   bool(info.get("shared"))))}
        if not out:
            info["without"] = _upstream(loop, root, info) if tip else info["cut"]
        info.setdefault("without", info["cut"])
        if out:
            _owe_follow(loop, fx, key, info)
    _hold_to(loop, fx)
    loop._save_state()


def _change_of(loop, fx: dict, root: Path, info: dict, was: tuple[str, str],
               tip: str, there: str | None, made: list[Commit],
               taken: dict[str, Commit], rebased: bool
               ) -> Commit | str | None:
    """What stands for `was`, (sha, subject), a commit of the pass's that is
    under no name on the branch nor on origin. The commit of the pass's own that
    somebody made in its place for the same entry, or that they squashed it
    into. Or the sha of one of origin's, which had the same change already: a
    rebase of the driver's own (`rebased`) drops a commit for nothing else. None
    where somebody took it out. Another slice's commit never stands for it by
    what it is called: each slice has a B1. So in a repo that sessions share,
    where theirs stand beside the pass's, origin alone is asked, and by the
    change alone."""
    sha, said = was
    if info.get("shared"):
        made, tip = [], there
    held = {c.sha for c in taken.values()}
    again = next((c for c in made if c.sha not in held for eid in fx["entries"]
                  if names_entry(said, eid) and names_entry(c.subject, eid)),
                 None)
    if again or not tip:
        return again
    stands = rebased or slice_commits.stands(loop, root, sha, tip)
    if stands is False:
        return None
    before = {c.sha: old for old, c in taken.items()}
    own = {c.sha for c in made} | held
    into = None if rebased else next(
        (c for c in reversed(slice_commits.changed_in(
            loop, root, sha, f"{info['cut']}..{tip}")) if c.sha in own
         and (c.sha not in before or _gained(loop, root, sha, before[c.sha],
                                             c.sha))), None)
    if into or not stands:
        return into
    theirs = slice_commits.changed_in(loop, root, sha,
                                      f"{info['cut']}..{there or tip}")
    return next((c.sha for c in theirs if slice_commits.stands(
        loop, root, sha, c.sha)), theirs[-1].sha if theirs else there or tip)


def _gained(loop, root: Path, sha: str, was: str, now: str) -> bool:
    """Whether the commit `was` came to have another content, as `now`, in a
    file that `sha` changed: what somebody squashed into it."""
    def held(at: str, name: str) -> str:
        return loop.git("rev-parse", "--verify", "--quiet", f"{at}:{name}",
                        root=root, check=False)

    return any(held(was, name) != held(now, name)
               for name in slice_commits.files(loop, root, sha))


def _taken_back(loop, fx: dict, root: Path, was: list[str], tree: str,
                shared: bool) -> str | None:
    """The commit that took back the change of `was`, [sha, subject], which
    `tree` holds and whose change is in it no more: a revert, or a test-fixer's.
    None where the change stands, and where a later commit for the same entry
    has another in its place, which in a `shared` repo no subject says."""
    sha, said = was
    if slice_commits.stands(loop, root, sha, tree) is not False:
        return None
    last = next(reversed(slice_commits.changed_in(
        loop, root, sha, f"{sha}..{tree}")), None)
    return None if last is None or not shared and any(
        names_entry(said, eid) and names_entry(last.subject, eid)
        for eid in fx["entries"]) else last.sha


def _fixing(loop) -> list[str]:
    """The repos with a test-fixer's round open."""
    return [rec["repo"] for rec in loop.state.get("base_dispatches") or ()
            if rec.get("role") == "test-fixer" and "as" not in rec]


def _found(was: dict[str, list[Commit]], pushed: dict[str, Commit],
           made: list[Commit], shared: bool) -> dict[str, Commit]:
    """`match` over the branch for what is not on origin. One that was gone is
    back where it is surely that one, and what was left out never is."""
    taken = {c.sha for c in pushed.values()}
    free = [c for c in made if c.sha not in taken]
    out: dict[str, Commit] = {}
    for part, keys in (("commits", SURE), ("gone", SURE),
                       ("commits", () if shared else LIKELY)):
        found = match([c for c in was[part] if c.sha not in {**pushed, **out}],
                      [c for c in free if c not in out.values()], keys)
        said = {c.sha: _named_in(c.subject) for c in was[part]}
        out |= {sha: c for sha, c in found.items()  # another entry's is not it
                if _named_in(c.subject) <= said[sha]}
    return out


def _named_in(subject: str) -> set[str]:
    """The entries that a commit's subject names."""
    return set(re.findall(r"(?<![A-Za-z0-9])[A-Z]\d+(?![A-Za-z0-9])", subject))


def _subject(fx: dict, was: str, now: str) -> str:
    """The subject a commit is known by: the one it has now, unless that lost
    the id of the entry it is for."""
    return now if all(names_entry(now, eid) for eid in fx["entries"]
                      if names_entry(was, eid)) else was


def _owe_follow(loop, fx: dict, key: str, info: dict) -> None:
    """What of the pass is on origin and in no push of the driver's, on record
    as owed a follow: somebody else pushed it, over a stop or before the
    delivery first looked."""
    unsettled = delivery_record._record(loop)["unsettled"]
    pushed = [row["commit"] for row in _pushes(loop, fx)
              if row["repo"] == key and row["pushed"]]
    late = [sha for sha in info["out"]
            if not _in(loop, Path(key), sha, *pushed)]
    if late and key not in unsettled:
        unsettled[key] = {"from": info["without"], "commit": late[-1]}


def _pushes(loop, fx: dict) -> list[dict]:
    """The pushes the pass made, in order."""
    return [row for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:]
            for row in rnd["pushes"]] if "rounds_before" in fx else []


# -- in a tree that other sessions share ----------------------------------------

def naming(loop, fx: dict, root: Path) -> list[list[str]]:
    """The commits that came into the base of `root`, a repo that other sessions
    share, the spec repo among them, since the pass first began (`since`), and
    that have the id of one of its entries in their subject: each its sha and
    that subject. It does not say whose they are, since each slice has a B1. In
    the spec repo one that changes nothing outside `slices/` is no fix, but a
    slice's record, this one's or another's."""
    since = fx["since"].get(str(root))
    return [[c.sha, c.subject] for c in slice_commits.log(
        loop, root, f"{since}..{loop._base_branch(root)}")
        if any(names_entry(c.subject, eid) for eid in fx["entries"])
        and _is_a_fix(loop, root, c.sha)] if since else []


def _is_a_fix(loop, root: Path, sha: str) -> bool:
    return not loop._is_spec_root(root) or any(
        not name.startswith("slices/")
        for name in slice_commits.files(loop, root, sha))


def read_shared(loop, fx: dict, verdict: dict | None) -> None:
    """What the pass made in the trees that other sessions share. **A commit
    there is the pass's where the verdict of its session reports it**
    (`commits`), whatever sha it has by now, and no other is. A repo of code
    that has one gets a record in `repos`, and goes out with the others. The
    spec repo's are `spec_commits`: the driver pushes that one after each
    session.

    `verdict` is None where the session did not end well. Then nobody can say
    whose a commit is that names an entry, and so it is where the list is
    missing or has a line that names no commit. Such a one is neither pushed
    nor lost: it stays where it is, on record as `unsure`, and its entry comes
    back as a card that names it (`unsure`)."""
    told = verdict.get("commits") if verdict else None
    read = [loop._reported_commit(entry) for entry in told] \
        if isinstance(told, list) else ["no list"]
    fx["spec_commits"], fx["unsure"] = [], {}
    for key, since in fx["since"].items():
        root = Path(key)
        if (fx["repos"].get(key) or {}).get("branch"):
            continue                    # shared no more, as this attempt began
        found = naming(loop, fx, root)
        mine = slice_commits.same(
            loop, root, [at[2] for at in read if not isinstance(at, str)
                         and Path(at[0]).resolve() == root.resolve()],
            [sha for sha, _ in found])
        commits = [row for row in found if row[0] in mine]
        if len(commits) < len(found) and any(isinstance(at, str)
                                             for at in read):
            fx["unsure"][key] = [row for row in found if row not in commits]
        if loop._is_spec_root(root):
            fx["spec_commits"] = commits
        elif commits:
            fx["repos"][key] = {
                "branch": None, "base": loop._base_branch(root),
                "shared": True, "cut": since, "commits": commits,
                "landed": None, "pushed": False}
        else:
            fx["repos"].pop(key, None)
    loop._save_state()


def of_an_older_plugin(loop, fx: dict) -> None:
    """A pass that a plugin up to 0.10.187 was stopped in, taken up behind its
    session: that one took the spec repo's commits by their subjects alone, and
    asked its session for no list. So nobody can say whose they are."""
    if "unsure" not in fx:
        spec = loop.spec_root
        fx["unsure"] = {str(spec): [
            row for row in fx.get("spec_commits") or ()
            if _is_a_fix(loop, spec, row[0])]}
        fx["spec_commits"] = []


def unsure(fx: dict, eid: str) -> str:
    """What the card of entry `eid` says of the commits on record as `unsure`
    that name it, empty where there are none."""
    said = []
    for key, rows in (fx.get("unsure") or {}).items():
        shas = [sha for sha, subject in rows if names_entry(subject, eid)]
        if shas:
            one = len(shas) == 1
            said.append(
                f"{_shas(shas)} in {Path(key).name}, which sessions share, "
                f"{'has' if one else 'have'} this entry's id in the subject and "
                f"{'stays' if one else 'stay'} there. Read whether "
                f"{'it is' if one else 'they are'} the fix, a part of it or "
                "another slice's work")
    return ". ".join(said)


# -- the record of an entry ----------------------------------------------------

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


# -- the stage ------------------------------------------------------------------

def refusal(state: dict, answer: tuple[str, str] | None) -> str | None:
    """Why the pass does not take the operator's `answer` its command
    carries, None where it does."""
    if answer is None:
        return None
    fx = state.get("fixes")
    fx = fx if isinstance(fx, dict) else {}
    if fx.get("stage") != STAGE:
        return (f"--{answer[0]} answers a stop of the pass's delivery, and it "
                f"is at {fx.get('stage') or 'no stage'}")
    stops = fx.get("stops") or [{}]
    if answer[0] == GO_ON and stops[-1].get("reason") not in GONE_OVER:
        return ("--go-on goes on over a red build or a failed rollout, and the "
                f"pass stopped on {stops[-1].get('reason') or 'neither'}")
    return None


def stands_open(state) -> str | None:
    """Why a run is not resumed over this state: its fixes pass stands stopped,
    and a run would take the pass's round for one of its own and ask in its
    place. None where none does."""
    fx = state.get("fixes") if isinstance(state, dict) else None
    if not isinstance(fx, dict) or state.get("run_phase") != "done" \
            or fx.get("stage") in (None, "done"):
        return None
    return ("the run of this slice is over, and its fixes pass stands stopped "
            f"at its {fx['stage']}. The pass's own command takes it up: "
            "run_loop.py fixes <slice>, as `wait` names it.")


def deliver(loop, fx: dict) -> None:
    """The stage from wherever a stop left it to its end: every repo's fixes on
    origin and followed, or left out. A stop leaves here as a Bailout or a
    Halted, the stage still open and each repo on its base. A leave-out does
    not: the round goes on over what is out already, until that came to its
    end too."""
    if "rounds_before" not in fx:
        fx["rounds_before"] = len(delivery_record._rounds(loop))
        fx["gates_before"] = delivery_record._record(loop)["gate_runs"]
        fx["run_pushed"] = push_ask.went_out(loop)
        for rnd in delivery_record._rounds(loop)[-1:]:
            if rnd["outcome"] is None:
                delivery_rounds._over(loop, rnd, delivery_record.BACK, "the run ended")
    with _scoped(loop, fx):
        delivery_commands.end_left(loop)
        try:
            _look(loop, fx)
            if not loop._pass_repos:
                loop.log("[fixes] no commit in any code repo — nothing to "
                         "gate, land or push there")
            while loop._pass_repos and not _over_already(loop, fx):
                if fx.get("reason"):
                    _let_go(loop, fx)
                    if not loop._pass_repos:
                        break
                try:
                    _take_up(loop, fx)
                    _round(loop, fx)
                    break
                except FixesLeftOut as out:
                    why = " ".join(out.reason.split())
                    fx["reason"] = fx.get("reason") or why
                    loop._save_state()
                    loop.log(f"[fixes] what is not on origin is left out: {why}")
        except BaseException:
            _stand_down(loop, fx)
            raise
        _settle(loop, fx)
        _tell_beside(loop, fx)
        _tell_found(loop, fx)
        _close_events(loop, fx)


def _over_already(loop, fx: dict) -> bool:
    """Whether the pass's round had come to its end when a stop cut the stage
    short behind it: another round would look at what is out once more."""
    return any(rnd["outcome"] is not None
               for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:])


def take(loop, answer: tuple[str, str] | None) -> None:
    """The operator's answer to the stop the pass is taken up from, on record
    before anything else is done: the command that `wait` names next, should
    this one be cut short, carries none. An answer to a red build or a failed
    rollout is about the push the pass stopped on, whatever was looked at
    since, and the same words given twice say it once. Left out where nobody
    could tell how a push ended, the pass does not ask that once more."""
    if answer is None:
        return
    fx, what = loop.state["fixes"], answer[0]
    words = " ".join(answer[1].split()) or "no word beside it"
    stop = (fx.get("stops") or [{}])[-1].get("reason")
    if what == LEAVE_OUT:
        fx["reason"] = f"the operator left it out: {words}"
    rows = _pushes(loop, fx)
    if stop in GONE_OVER:
        at = fx.pop("asked_on", None)
        rows = [row for row in rows if [row["repo"], row["commit"]] == at]
        if rows and rows[-1]["outcome"] != delivery_record.ALL:
            for row in rows:
                row["went_on"] = words
            delivery_rollouts._ended(loop, rows[-1], delivery_record.ACCEPTED if stop == RED
                                     else delivery_record.FAILED)
    elif what == LEAVE_OUT and rows and _untold(rows[-1]):
        rows[-1]["went_on"] = words
        delivery_rollouts._ended(loop, rows[-1], delivery_record.OVERTAKEN)
        delivery_record._record(loop)["unsettled"].pop(rows[-1]["repo"], None)
    loop._save_state()
    loop.log(f"[fixes] the operator's answer: {what}, \"{words}\"")


def _untold(row: dict) -> bool:
    """Whether the command that follows the push `row` could not tell."""
    ran = row["follow"]
    return row["pushed"] and row["outcome"] is None and ran is not None \
        and ran["exit"] not in delivery_commands.FOLLOW_SAID


# -- the branches, the bases, and who else is there ----------------------------

def _own_branches(loop, fx: dict) -> Iterator[tuple[Path, dict]]:
    """The repos the pass has a branch in, each with its record."""
    return ((Path(key), info) for key, info in fx["repos"].items()
            if not info.get("shared") and info.get("branch"))


def _is(loop, root: Path, branch: str) -> bool:
    return bool(loop.git("branch", "--list", branch, root=root))


def _look(loop, fx: dict) -> None:
    """What became of the pass's repos over a stop, before anything is done:
    a rebase that a kill cut short is ended, origin is fetched, a push that
    nobody saw the end of is asked about, and the commits are found again
    (`_read`)."""
    for root, info in _own_branches(loop, fx):
        _end_rebase(loop, root, info)
        if "out" not in info:
            _adopt(loop, root, info)
    for key in fx["repos"] if loop._push_on() else ():
        try:
            loop._fetch_origin(Path(key))
        except Bailout as e:
            loop.log(f"[fixes] origin not fetched in {Path(key).name}: "
                     + " ".join(e.details.split())[:300])
            continue
        for row in _pushes(loop, fx):
            if row["repo"] == key and row["outcome"] is None:
                row["pushed"] = row["pushed"] or _in(
                    loop, Path(key), row["commit"],
                    f"refs/remotes/origin/{row['base']}")
    _read(loop, fx)
    for root, info in _own_branches(loop, fx):
        # deleted by a pass that was cut short at its end
        if info["commits"] and not _is(loop, root, info["branch"]):
            loop.git("branch", info["branch"],
                     info["out"][-1] if info["out"] else info["base"],
                     root=root)


def _adopt(loop, root: Path, info: dict) -> None:
    """A pass that an older plugin had taken into its base: its commits, as
    the base has them by now, go back to the branch."""
    base, there = info["base"], _origins(loop, root, info)
    if not (there and _is(loop, root, info["branch"])):
        return
    held = slice_commits.log(loop, root, f"{there}..{base}")
    mine = [c for sha, _ in info["commits"]
            for c in slice_commits.log(loop, root, "-1", sha)]
    if held and mine and len(match(mine, held, SURE)) == len(mine) == len(held):
        if loop._current_branch(root) != base:
            loop.git("checkout", base, root=root)
        loop.git("branch", "-f", info["branch"], base, root=root)
        loop.git("checkout", info["branch"], root=root)
        loop.git("branch", "-f", base,
                 loop.git("merge-base", there, base, root=root), root=root)


def _end_rebase(loop, root: Path, info: dict) -> None:
    """The driver's rebase of the branch onto origin, which stood at `taking`
    before it, over: one that a kill cut short is taken back. One that moved the
    branch is told to `_read` (`rebased`): what is on it no more is on origin.
    A rebase that somebody else has under way there is left, and stops the pass
    (`_take_up`)."""
    was, line = info.pop("taking", None), info["branch"]
    if not was:
        return
    if loop._merge_under_way(root):
        put_aside.tree(loop, "fixes", root)     # the abort throws an edit away
        loop.git("rebase", "--abort", root=root, check=False)
        loop.log(f"[fixes] the rebase of {line} in {root.name} that the "
                 "driver was killed in is taken back")
    elif loop.git("rev-parse", "--verify", "--quiet", f"refs/heads/{line}",
                  root=root, check=False) != was:
        info["rebased"] = True


def _take_up(loop, fx: dict) -> None:
    """Each repo of the pass on its branch, and the test-fixer's round a stop
    left open there finished. With the fixes left out neither is wanted: what
    is out is followed whatever is checked out, and nothing of that round is to
    go out."""
    if fx.get("reason"):
        _looked(loop)
        loop._drop_reattach()
        return
    for root, info in _own_branches(loop, fx):
        base = info["base"]
        if info["commits"] and not info["out"] and loop._push_on() \
                and not _in(loop, root, info["cut"],
                            f"refs/remotes/origin/{base}"):
            raise FixesLeftOut(
                f"{base} in {root.name} held commits origin/{base} lacks when "
                "the fixes branch was cut, and the pass pushes its own alone")
    _onto_branches(loop, fx)
    was = loop.state.get("stood") or {}
    for root in map(Path, _fixing(loop)):
        # what came in beside the round's own work, or, after a kill, may have
        stood = was.get(str(root))
        if loop._worktree_dirty(root):
            if stood and not (over_a_stop.a_rounds(loop, root)
                              and over_a_stop.as_left(loop, root, stood)):
                raise _dirty(root)
            if not stood:
                over_a_stop.aside(loop, root)
        info = fx["repos"].get(str(root)) or {}
        over_a_stop.fixer(loop, root, info.get("branch")
                          or loop._base_branch(root), stood)
    _looked(loop)
    if _fixing(loop):       # a session goes back to its work there
        loop._fixes_setup()
    delivery_gate.finish_open_round(loop)
    for root, info in _own_branches(loop, fx):
        if info["commits"] and loop._worktree_dirty(root):
            raise _dirty(root)


def _looked(loop) -> None:
    """What came in over the stop is seen to: how this driver leaves the repos
    is its own to say from here on. Where it stops before that, what the one
    before it took down stands."""
    loop.state.pop("stood", None)
    loop._looked = True


def _onto_branches(loop, fx: dict) -> None:
    """The pass's branch checked out in each of its repos. Another run's branch
    and edits on the base stop the pass, since neither is its own to move."""
    for root, info in _own_branches(loop, fx):
        base, line = info["base"], info["branch"]
        if not info["commits"] or (at := loop._current_branch(root)) == line:
            continue
        if at != base:
            raise Bailout("blocked", details=f"{root} is on {at}, neither on "
                          f"{base} nor on the pass's own {line}: another run's "
                          "branch, which the fixes pass does not move. Take "
                          "the pass up once it is back.")
        if loop._worktree_dirty(root):
            raise _dirty(root)
        loop.git("checkout", line, root=root)


def _dirty(root: Path) -> Bailout:
    return Bailout("blocked", details=f"{root} holds uncommitted changes that "
                   "are not the fixes pass's. Commit them elsewhere or put "
                   "them away, then take the pass up.")


def _stand_down(loop, fx: dict) -> None:
    """A stop: each repo back on its base, for whoever works there next. One
    with a test-fixer's round open, or with edits in its tree, stays as it is
    for the command that takes the pass up. Never a failure."""
    fixing = _fixing(loop)
    for root, info in _own_branches(loop, fx):
        with contextlib.suppress(Bailout, OSError):
            if str(root) not in fixing \
                    and loop._current_branch(root) == info["branch"] \
                    and not loop._worktree_dirty(root):
                _catch_up(loop, root, info)
                loop.git("checkout", info["base"], root=root)


def _catch_up(loop, root: Path, info: dict) -> None:
    """The base brought up to what is on origin of the pass's, where it
    fast-forwards: somebody who committed on it keeps it as it is."""
    base, out = info["base"], info.get("out")
    if out and _in(loop, root, base, out[-1]):
        loop._git_attempt(*(("merge", "--ff-only", out[-1])
                            if loop._current_branch(root) == base else
                            ("branch", "-f", base, out[-1])), root=root)


def _let_go(loop, fx: dict) -> None:
    """What is not on origin off the pass, each commit kept on a branch and on
    record as `left`. A repo with nothing out has its own branch for that, and
    is the pass's no longer. One with something out goes on with that: what
    came behind it has a branch beside (`put_aside.name_tip`), and the pass's
    goes back to what origin has. Where a push went out or did not and origin
    cannot be asked, nobody can say what is left, so the pass stops."""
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
    _read(loop, fx)
    for key, info in list(loop._pass_repos.items()):
        root = Path(key)
        rest = [row for row in info["commits"] if row[0] not in info["out"]]
        if not rest and (info.get("shared") or not delivery_repos._ahead(
                loop, root, info["base"])):
            continue
        if not info.get("shared"):
            if loop._current_branch(root) == info["branch"]:
                put_aside.tree(loop, "fixes", root)
            if info["out"]:
                info["kept_on"] = put_aside.name_tip(
                    loop, "fixes", root, [sha for sha, _ in rest], info["tip"])
                # a fix has its card, and a test-fixer's commit its question
                mine = slice_commits.same(loop, root, _reported(loop, root),
                                          [sha for sha, _ in rest])
                if theirs := [sha for sha, said in rest if sha not in mine
                              and not any(names_entry(said, eid)
                                          for eid in fx["entries"])]:
                    put_aside.keep(loop, "fixes", root, theirs, info["tip"])
            else:
                loop.state.setdefault("fixes_left", {})[key] = info["tip"]
        held = info.get("left", [])
        info["left"] = held + [row for row in rest if row not in held]
        info["commits"] = [row for row in info["commits"] if row not in rest]
        if not info["out"] or _seen_through(loop, fx, key, info):
            delivery_record._record(loop)["unsettled"].pop(key, None)
        # an empty commit that was to have a red build made again goes with the
        # rest, and that build is asked about anew
        anew = [row["commit"] for row in _pushes(loop, fx) if row["repo"] == key
                and row.get("again") in [sha for sha, _ in rest]]
        for row in _pushes(loop, fx):
            if row["repo"] == key and row["commit"] in anew:
                for mark in ("again", "asked", "asks", "stop"):
                    row.pop(mark, None)
        loop._save_state()      # before the branch lets go of them
        if info["out"] and not info.get("shared"):
            to, line = _upstream(loop, root, info), info["branch"]
            loop.git(*(("reset", "--hard", to)
                       if loop._current_branch(root) == line else
                       ("branch", "-f", line, to)), root=root)
        loop.log(f"[fixes] {len(rest)} commit(s) in {root.name} left out"
                 + ("" if info.get("shared") else f", on {kept_on(info)}"))
    _hold_to(loop, fx)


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


# -- the round -----------------------------------------------------------------

def _round(loop, fx: dict) -> None:
    """The pass's round of Delivery (delivery.deliver has the run's), which
    stays open over a stop. It differs in four things. It takes a moved origin
    whatever `take_origin` says, since nobody else would, and the gate runs
    again over what that brought, with no full test run. The project's own
    commands deliver, or a plain push does, also where the plan had the slice
    delivered by hand: the pass has no session to do it. It has no plan to look
    at. And a red goes `PASS`'s way.

    With what is not on origin left out, it is the round of what is out alone:
    nothing is owed before a push any more, and there is none but the empty
    commit by which the operator has a red build made again."""
    rnd = delivery_rounds._open_round(loop)
    if rnd.get("pass") is None:
        rnd["pass"] = "fixes"
        for gate in delivery_record._record(loop)["gates"].values():
            gate.pop("gate_red", None)      # the run's last, and answered
    _look_again(loop, rnd)
    if loop._push_on():     # a stop can stand for days: before the first gate
        _onto_origin(loop, fx)
    while True:
        delivery_rounds._first_table(loop, rnd)
        _read(loop, fx)
        left = bool(fx.get("reason"))
        if loop._push_on():     # on record before a stop, over which another
            delivery_repos._anything_owed(loop)       # hand may push
        going = not left or bool(delivery_repos._going(loop))
        stood = {key: info["tip"] for key, info in loop._pass_repos.items()}
        read: dict[str, str] = {}
        if not left:
            _hold(loop, fx)
            _ask_push(loop, fx)
        if going:
            _onto_branches(loop, fx)
        loop._fixes_setup()     # what runs a suite from here on finds it so
        if going:
            try:
                if delivery_gate._gate(loop, rnd, PASS) == delivery_road.FIXED:
                    continue
            except Bailout as late:
                if late.reason != "timeout":
                    raise _or_left_out(loop, fx, late) from None
                _late(loop, rnd, stood, late.details)
                continue
            read = delivery_checks._checks(loop, rnd, PASS)
        if not loop._push_on():
            _land_here(loop, fx)
            loop.log("[fixes] the project does not push — the fixes stay local")
            delivery_rounds._over(loop, rnd, delivery_record.KEPT)
            return
        if _onto_origin(loop, fx):
            continue
        if delivery_repos._anything_owed(loop) and loop.devlock.configured \
                and not loop.devlock.held:
            loop._acquire_devlock("fixes delivery")
            continue            # origin may have moved up to here
        owed_ = delivery_turns._next(loop, rnd)
        if owed_ is None:
            failed = any("went_on" in row and row["outcome"] == delivery_record.FAILED
                         for row in rnd["pushes"])
            delivery_rounds._over(loop, rnd, LEFT if left else
                                  delivery_record.FAILED if failed else delivery_record.ALL,
                                  fx.get("reason"))
            return
        root, base, row = owed_
        if row is None and not delivery_checks._as_read(loop, root, base, stood, read):
            continue            # the gate and the checks come first
        if delivery_push._send(loop, rnd, root, base, row, PASS) == delivery_record.FAILED:
            _ask_rollout(loop, fx, rnd["pushes"][-1])


def _onto_origin(loop, fx: dict) -> bool:
    """A moved origin taken into the pass's branches (`_take_test_origin`),
    whether one was. One that cannot be leaves the fixes out. It is on record
    while it goes on: a rebase that a kill cuts short is the driver's to end
    (`_end_rebase`)."""
    for root, info in _own_branches(loop, fx):
        info["taking"] = loop.git("rev-parse", "--verify", "--quiet",
                                  f"refs/heads/{info['branch']}", root=root,
                                  check=False)
    loop._save_state()
    took = loop._take_test_origin()
    for root, info in _own_branches(loop, fx):
        _end_rebase(loop, root, info)
        _up_to_out(loop, root, info)
    loop._save_state()
    if behind := delivery_repos._left(loop):
        raise FixesLeftOut("origin moved, and the driver could not take it "
                           "in: " + "; ".join(f"{root.name}, {why}"
                                              for root, why in behind))
    return took


def _up_to_out(loop, root: Path, info: dict) -> None:
    """The pass's branch on what origin has of it, where somebody pushed that
    from elsewhere and nothing else is left on the branch: what is followed is
    what the branch has out."""
    line = info["branch"]
    for sha in info["out"]:
        if not _in(loop, root, sha, line) and _in(loop, root, line, sha):
            loop.git(*(("merge", "--ff-only", sha)
                       if loop._current_branch(root) == line else
                       ("branch", "-f", line, sha)), root=root)


def _land_here(loop, fx: dict) -> None:
    """The fixes on each base, for good, in a project that does not push. One
    that somebody else committed on since the branch was cut leaves them
    out."""
    for root, info in _own_branches(loop, fx):
        if info["commits"]:
            base, line = info["base"], info["branch"]
            if theirs := slice_commits.log(loop, root, f"{line}..{base}"):
                raise FixesLeftOut(
                    f"{base} in {root.name} holds {_not_ours(theirs)}. The "
                    "fixes cannot go in as a fast-forward")
            loop.git("checkout", base, root=root)
            loop.git("merge", "--ff-only", line, root=root)


def _not_ours(theirs: list[Commit]) -> str:
    return (f"{len(theirs)} commit(s) that are not the fixes pass's: "
            + "; ".join(f"`{c.sha[:12]}` {c.subject}" for c in theirs[-5:]))


def _or_left_out(loop, fx: dict, stop: Bailout) -> Bailout:
    """A stop over the environment that asks the operator, with the way out
    that ends the pass beside it."""
    for ask in stop.asks or () if stop.question else ():
        ask.setdefault("options", [DONE]).append(_leave(loop, fx))
    return stop


PUSH = "Push them"
DONE = {"label": "Done", "line": "The pass goes on from where it stopped."}


def _look_again(loop, rnd: dict) -> None:
    """The push whose rollout failed as the pass stopped, followed once more
    unless the operator went on over it: a rollout that was late, or that was
    put right since, reads as delivered then."""
    for row in rnd["pushes"][-1:]:
        if row["outcome"] == delivery_record.FAILED and "went_on" not in row:
            delivery_record._record(loop)["unsettled"][row["repo"]] = {
                "from": row["from"], "commit": row["commit"]}
            loop._save_state()


def _late(loop, rnd: dict, stood: dict, details: str) -> None:
    """A gate past its time, once more on the same trees, and then the fixes
    are left out."""
    if stood in rnd.setdefault("late", []):
        raise FixesLeftOut("the fixes were made, and the gate timed out on "
                           f"them twice ({details})")
    rnd["late"].append(stood)
    loop._save_state()
    loop.log("[fixes] the gate timed out with the fixes — once more on the "
             f"same tree before they are left out ({details})")


# -- a red ----------------------------------------------------------------------

def _gate_red(loop, rnd: dict, root: Path, cmd: str, log: Path,
              start: int) -> str | None:
    """A red of the pass's gate. None where the gate goes on over it: run once
    more on the same tree first, then passed over where a run's gate would
    (`delivery_gate._passed_over`), or where the same command is red on the commit
    the fixes stand on. Any other is theirs: the test-fixer has a round where
    it is a suite of the pass's own repo, and what stands after it leaves the
    fixes out. One of the suite that the full test run noted is on record
    already, so it gets no entry more."""
    loop.devlock.release(loop.log)      # each look runs the gate once more
    again = rnd.setdefault("again", [])
    at = [str(root), cmd, loop._tree_now(root)]
    if at not in again:
        again.append(at)
        loop._save_state()
        loop.log(f"[fixes] `{cmd}` in {root.name} is red with the fixes — once "
                 "more on the same tree before anything is concluded")
        return None
    row = delivery_gate._gate_row(loop, rnd, root, cmd, log)
    if delivery_gate._passed_over(loop, rnd, root, row, cmd, log, start, True):
        return None
    run = delivery_gate._keep_run(loop, rnd, f"the fixes pass's gate, round "
                                  f"{rnd['round']}", [row])
    if "held" in row:
        return _held_red(loop, rnd, root, row, cmd, log)
    outcome, bare = loop._red_without(root, cmd, log, start)
    if outcome == "red":
        if row["verb"] != "test" or loop._noted_red(
                root, row["component"]) is None:
            _report_older(loop, root, row, cmd,
                          "and once more on the commit they stand on, so it "
                          "is older than they are",
                          f"\n- the run without them: {bare}")
        delivery_gate._accept(loop, rnd, root, cmd, log,
                              f"red without the fixes too ({bare})")
        return None
    said = ""
    if delivery_gate._fixable(loop, row) and not loop.state["fixes"].get("reason"):
        if delivery_gate._fixer_settles(loop, run, row):
            return delivery_road.FIXED
        rec = loop._suite_fixer(row)
        said = (". " + red_run.fixer_said(rec, run["run"])) if rec else ""
    raise FixesLeftOut(
        # the logs by their names: the slice's folder moves as it is closed
        f"the fixes were made, and `{cmd}` in {root.name} is red with them on "
        f"two runs ({log.name})"
        + WITHOUT.get(outcome, ", and the run without them says nothing of it")
        + f" ({bare.name})" + said)


# What the run on the commit the fixes stand on said of a red that is theirs.
WITHOUT = {"green": " and green without them",
           "other_red": ", and without them it is red on other tests"}


def _held_red(loop, rnd: dict, root: Path, row: dict, cmd: str,
              log: Path) -> None:
    """A red of a component of `root` whose files another repo holds. No run
    without the fixes can be made of one: a worktree of `root` has none of
    those files. So it is the fixes' where they changed that repo, and else it
    is not."""
    held = Path(row["held"]).name if row["held"] else "no repo"
    if row["held"] in loop._pass_repos:
        raise FixesLeftOut(
            f"the fixes were made, and `{cmd}` in {root.name}, whose files are "
            f"in {held}, is red with them on two runs ({log.name})")
    _report_older(loop, root, row, cmd,
                  f"and its files are in {held}, which they did not change")
    delivery_gate._accept(loop, rnd, root, cmd, log,
                          f"its files are in {held}, which the fixes did not change")


def _report_older(loop, root: Path, row: dict, cmd: str, why: str,
                  more: str = "") -> None:
    """The entry of a red the fixes did not make, once a command: `why` that is
    known, and `more` of what the runs left."""
    verb, name = row["verb"], red_run.suite(row)
    headline = f"{name}'s {verb} is red without the fixes pass's commits too"
    if find_by_headline(loop.slice_dir, "defect", headline):
        return
    loop._report(
        "defect", headline,
        f"`{cmd}` went red twice in {root.name} with the fixes in, {why}. The "
        "slice's full test run did not leave it red.\n\n"
        f"- the run with the fixes: {row['log']}{more}",
        consequence=f"this {verb} goes red in any run, a phase's gate, a full "
                    "test run or CI, until it is fixed. The fixes went out "
                    "past it.",
        provenance="witnessed — the fixes pass's gate",
        proposal=f"card: make {name}'s {verb} pass, starting from the runs "
                 "above",
        labels=loop._noted_labels(row))


def _build_red(loop, run: dict, rows: list[dict]) -> bool:
    """A red build's rows: each suite has its round of the test-fixer's and
    its place, before the slice or in it, as in a run (`red_run.course`), and
    whatever stands is the operator's. No phase is appended. With the fixes
    left out there is no round either: its commit would not go out."""
    for row in rows if not loop.state["fixes"].get("reason") else ():
        red_run.course(loop, run, row)
    return False


# -- the stops --------------------------------------------------------------------

def _ids(fx: dict, waiting: list[str]) -> str:
    """The entries with a commit that waits in `waiting`, empty for none: a
    test-fixer's commit is no entry's."""
    ids = _entries(fx, waiting, waiting=True)
    return _join(ids) if ids else ""


def _entries(fx: dict, repos=None, waiting: bool = False) -> list[str]:
    """The entries whose fixes are in `repos`, all the pass's where None; given
    `waiting`, those with a commit that is not on origin."""
    subjects = [subject for key, info in fx["repos"].items()
                if repos is None or key in repos
                for sha, subject in info["commits"]
                if not waiting or sha not in info.get("out", ())]
    return [eid for eid in fx["entries"]
            if any(names_entry(subject, eid) for subject in subjects)]


def _named(loop, fx: dict, repos=None, waiting: bool = False) -> str:
    """The same entries as a question's body names them, each with what it
    says: the operator reads it cold."""
    said = {entry["id"]: owed._told(entry)["headline"]
            for entry in _read_store(loop.slice_dir)["entries"]}
    named = [f"\"{said.get(eid) or 'a fix'}\" ({eid})"
             for eid in _entries(fx, repos, waiting)]
    return _join(named) if named else "the pass's"


def _waiting(loop) -> list[str]:
    """The repos with something of the pass's that is not on origin."""
    return [key for key, info in loop._pass_repos.items()
            if not info["pushed"]]


def _leave(loop, fx: dict) -> dict:
    """The option that ends the pass: `--leave-out`."""
    waiting = _waiting(loop)
    own = [key for key in waiting if not fx["repos"][key].get("shared")]
    ids = _ids(fx, waiting)
    line = (f"What is not on origin{f', {ids},' if ids else ''} stays on a "
            "branch of its own"
            + (" and comes back to you as a card that names it." if ids else
               ".") if own else "Nothing more of the pass goes out.")
    if len(own) < len(waiting):
        line += (" What is committed in a shared repo stays there, and goes out "
                 "with that repo's next push.")
    if any(info["out"] for info in loop._pass_repos.values()):
        line += " What is on origin stays there."
    return {"label": "Leave the fixes out", "line": line}


def _where(fx: dict, keys: list[str]) -> str:
    """Where the fixes of these repos stand while they wait, for whoever puts
    something right by hand."""
    own = [key for key in keys if not fx["repos"][key].get("shared")]
    shared = [Path(key).name for key in keys if key not in own]
    said = []
    if own:
        info = fx["repos"][own[0]]
        said.append(
            f"The fixes stand on the branch `{info['branch']}` in "
            f"{_join([Path(key).name for key in own])}, and the base branch is "
            "without them. What has to come out of a commit comes out there, "
            "and what is committed there goes out with them.")
    if shared:
        said.append(f"In {_join(shared)}, a tree that sessions share, they "
                    "stand on the branch that is checked out there, and "
                    "anybody's push there takes them out meanwhile.")
    return " ".join(said)


def _hold(loop, fx: dict) -> None:
    """Stops the pass (`owed_hold`) on an entry owed before the push that one
    of its own sessions entered, or that they wrote on since the pass began:
    an entry they fix can turn out to hold the push up. Every other the
    operator has seen: they were asked about it before the slice went out, or
    have answered the report."""
    if "known" not in fx:
        return      # a pass an older plugin began
    noted = fx.get("noted") or {}
    try:
        due = [(entry, {owed.PUSH: why[owed.PUSH]})
               for entry, why in owed._still_owed(loop)
               if owed.PUSH in why and (
                   not entry.get("ruling") if entry["id"] not in fx["known"]
                   else let_out.raised(entry, noted.get(
                       entry["id"], len(entry["notes"]))))]
        due, failed = owed._unmet(loop, due)
    except ReportError as e:
        raise Bailout("protocol_failure", details="the close-out report cannot "
                      "be read for what the fixes owe before their push "
                      f"({e}) — fix it, then take the pass up") from None
    if not due:
        return
    asks = []
    waiting = _waiting(loop)
    leave = _leave(loop, fx)
    for entry, why in due:
        told, action = owed._told(entry), entry.get("kind") == "action"
        opening = (
            "Do this before the fixes go out: " if action else
            "I recommend leaving the fixes out: what a push has sent out "
            "cannot be taken back, and this pass has no phase to fix it in. ")
        waits = (f"Their push waits on it, since {owed._marked(entry, why[owed.PUSH])}. "
                 + ("It was entered" if entry["id"] not in fx["known"] else
                    "That was written on it")
                 + f" while they were made. What waits is "
                 f"{_named(loop, fx, waiting, waiting=True)}. "
                 + _where(fx, waiting))
        unmet = failed.get(entry["id"]) or ()
        own = list(entry.get("options") or ())
        ask = ({"kind": "action", "headline": told["headline"],
                "options": [*(own or [DONE]), leave],
                **({"check": entry["check"]} if entry.get("check") else {})}
               if action else
               {"kind": "decision",
                "headline": "Leave the fixes out, or push them with this: "
                            f"{told['headline']}",
                "options": [leave, {"label": "Go on",
                                    "line": "The push goes out with this as it "
                                            "stands, on your word."}],
                "recommend": leave["label"]})
        asks.append({**ask, "id": entry["id"], "body": "\n\n".join(
            [opening + waits,
             *(["**Not met yet:**\n\n" + "\n".join(f"- {u}" for u in unmet)]
               if unmet else ()),
             *map(owed._kept, owed._section(entry)),
             *(["What was written on it since:\n\n" + "\n\n".join(
                 owed._quote(note["text"])
                 for note in entry["notes"][noted[entry["id"]]:])]
               if entry["id"] in fx["known"] else ()),
             *(["What it offers of its own:\n\n" + "\n".join(
                 f"- {option['label']}: {option['line']}" for option in own)]
               if own and not action else ())])})
    raise Bailout(
        "owed_hold", question=True, asks=asks,
        details="owed before the push of the fixes, neither struck nor "
                "cleared: " + ", ".join(entry["id"] for entry, _ in due))


def _ask_push(loop, fx: dict) -> None:
    """Stops the pass (`push_ask`) before its first push where a fix would go out
    in a repo that the operator agreed to no push of, and that the run did not
    push either: a push that deploys wants their word where no grant has it
    (push_ask.py)."""
    new = [root for root, _ in push_ask.unasked(loop, delivery_repos._going(loop))
           if str(root) not in (fx.get("run_pushed") or ())]
    if not new:
        return
    names, keys = _join([root.name for root in new]), list(map(str, new))
    raise Bailout(
        "push_ask", question=True,
        details=f"nobody was asked about a push of {names}. A fix is to go out "
                "there, the run pushed nothing in it, and no grant covers a push "
                "that deploys. The pass taken up again names it with "
                "`--ask-push`, or ends with `--leave-out`.",
        asks=[{
            "kind": "decision",
            "headline": f"Push the fixes in {names}, which deploys",
            "body": "I recommend it: you ruled "
                    f"{_named(loop, fx, keys, waiting=True)} `fix now`, and "
                    "nothing of that is on a stage before this push. The driver "
                    "gates it first and has the project's checks read it. The "
                    f"slice's run pushed nothing in {names}, so no push there was "
                    f"put to you. {push_ask.deploys(loop)}\n\n"
                    f"{_where(fx, keys)}",
            "options": [{"label": PUSH,
                         "line": f"The fixes in {names} go out once their gate "
                                 "is green, and deploy."}, _leave(loop, fx)],
            "recommend": PUSH}])


def _check_hold(loop, root: Path, base: str, ran: dict, over: str) -> None:
    """The stop on a check that holds the push. As in a run nothing passes one
    that the file names but the check itself."""
    said = delivery_checks._held_said(root, base, ran, over)
    gone = check_table.dropped(loop, root, ran["cmd"])
    fx, key = loop.state["fixes"], str(root)
    waits = ("What waits there was committed since the fixes went out, by the "
             "test-fixer or over a stop, and it is not on origin."
             if fx["repos"][key]["out"] else
             f"What waits there is {_named(loop, fx, [key])}, ruled "
             "`fix now` and gated, and it is not on origin.")
    raise Bailout(
        "delivery_hold", question=True,
        details=f"the project's check before the push holds the fixes. {said} "
                f"(output: {ran['log']}). The pass taken up again runs the "
                "check again." + (check_table.READ_HERE if gone else ""),
        about=check_table.about(root, ran["cmd"], gone),
        asks=[{
            "kind": "decision",
            "headline": f"Clear what holds {root.name}'s push, or leave the "
                        "fixes out",
            "body": f"The project's check before a push did not pass: {said}. "
                    f"{waits} {_where(fx, [key])}\n\n"
                    + (gone or delivery_checks.HOLD_ADVICE)
                    + f"The end of its output:\n\n{_tail(ran['log'])}",
            "options": [delivery_checks.CLEAR,
                        check_table.RETIRE if gone else delivery_checks.ACCEPT,
                        _leave(loop, fx)],
            "recommend": delivery_checks.CLEAR["label"]}])


def _behind(loop, fx: dict) -> str:
    """What going on over a push means for the repos behind it."""
    waiting = _waiting(loop)
    return (f" Then {_ids(fx, waiting) or 'what waits'} goes out, in "
            f"{_join([Path(key).name for key in waiting])}." if waiting else "")


def _left_beside(fx: dict, key: str) -> list[str]:
    """The paragraph of a question put once something was left out: what that
    was, since the cards say it only behind the pass's end."""
    if not fx.get("reason"):
        return []
    beside = fx["repos"][key].get("kept_on")
    return ["What was not on origin is left out by now, and its entries come "
            f"back as cards: {fx['reason']}."
            + (f" What came behind this push is on the branch `{beside}`."
               if beside else "")]


def _ask_build(loop, name: str, root: Path, row: dict, rows: list[dict],
               rebuilt: bool) -> None:
    """The stop on a red build. The recommendation is another build until one
    came out red as well, or the tests are red here too: then a card, since the
    pass has no phase that fixes it."""
    fx = loop.state["fixes"]
    _read(loop, fx)
    fx["asked_on"] = [row["repo"], row["commit"]]
    here = [r for r in rows if r["component"]]
    body, details, fixer = delivery_red_build._build_facts(loop, name, rows)
    go_on, build = "Go on", delivery_red_build.BUILD_AGAIN["label"]
    why = ("I recommend a card for it: a second build of the same code was "
           "red, so a third would most likely be as well." if rebuilt else
           "I recommend a card for it: the tests are red in this environment "
           "too, so another build would most likely be red as well."
           if here else delivery_red_build._why_again(rows[0]))
    raise Bailout(
        "delivery_red", question=True,
        details=f"{name} is red, and the fixes pass has no phase to send it "
                "to:\n" + "\n".join(details)
                + "\nThe pass taken up again follows the same commit, and has "
                  "it built again where it is still red.",
        asks=[{
            "kind": "decision",
            "headline": f"How the fixes go on after a red build of {root.name}",
            "body": "\n\n".join([
                f"{_named(loop, fx, [str(root)])} is on origin, and the build of "
                f"`{row['commit'][:12]}` is red on "
                f"{', '.join(red_run.suite(r) for r in rows)}."
                + (" The test-fixer did not settle it." if fixer else "")
                + f" {why}", *_left_beside(fx, str(root)), *body]),
            "options": [
                delivery_red_build.BUILD_AGAIN,
                {"label": go_on,
                 "line": "The fixes stay on origin with their build red, and "
                         "the red is filed as a card." + _behind(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop) else ())],
            "recommend": go_on if rebuilt or here else build}])


def _ask_rollout(loop, fx: dict, row: dict) -> None:
    """The stop on a failed rollout: nobody but the operator looks at the
    stage behind this pass."""
    _read(loop, fx)
    said = next((was["event"] for was in _pushes(loop, fx) if "event" in was
                 and (was["repo"], was["commit"]) == (row["repo"],
                                                      row["commit"])), None)
    if said:                # the same push, looked at again
        row["event"] = said
    fx["asked_on"] = [row["repo"], row["commit"]]
    name, ran = Path(row["repo"]).name, row["follow"]
    delivery_rollouts._rollout_entry(
        loop, row, "Notable events",
        f"The rollout of {name} at {row['commit'][:12]} failed",
        "what the stage runs is not known. The fixes pass stopped on it and "
        "asked.")
    raise Bailout(
        ROLLOUT, question=True,
        details=f"{row['commit'][:12]} in {name} is on origin with its build "
                f"green, and its rollout failed or did not come: "
                f"`{ran['cmd']}`, {delivery_commands._exited(ran)} (output: "
                f"{ran['log']}).",
        asks=[{
            "kind": "decision",
            "headline": f"What becomes of the fixes whose rollout in {name} "
                        "failed",
            "body": f"{_named(loop, fx, [row['repo']])} is on origin as "
                    f"`{row['commit'][:12]}` with its build green, and "
                    f"`{ran['cmd']}` says that its rollout failed or did not "
                    "come. I recommend looking again, once you have put right "
                    "what stopped it if anything did: a rollout that was only "
                    "late reads as delivered then.\n\nThe end of its output:"
                    f"\n\n{_tail(ran['log'])}"
                    + "".join(f"\n\n{part}" for part in
                              _left_beside(fx, row["repo"])),
            "options": [
                {"label": "Look again",
                 "line": "The driver follows the same push once more. That "
                         "starts no build and pushes nothing."},
                {"label": "Go on",
                 "line": "The fixes are recorded as on origin with their "
                         "rollout failed." + _behind(loop, fx)},
                *([_leave(loop, fx)] if _waiting(loop) else ())],
            "recommend": "Look again"}])


def _tell_beside(loop, fx: dict) -> None:
    """What somebody committed on a base while the pass was at work, in a repo
    of which it has something out: an event for the operator, who may have meant
    it to go out with the fixes. It went nowhere, and the base has parted from
    origin there."""
    for root, info in _own_branches(loop, fx):
        base, there = info["base"], _origins(loop, root, info)
        if not there or not info["out"]:
            continue
        theirs = slice_commits.log(loop, root, f"{there}..{base}",
                                   f"^{info['cut']}", f"^{info['branch']}"
                                   if _is(loop, root, info["branch"]) else
                                   f"^{info['out'][-1]}")
        headline = (f"{base} in {root.name} has commits that did not go out "
                    "with the fixes")
        if not theirs or find_by_headline(loop.slice_dir, "event", headline):
            continue
        loop._report(
            "Notable events", headline,
            f"It holds {_not_ours(theirs)}. They came there while the pass was "
            "at work. The pass pushes its own commits alone, so origin has the "
            f"fixes without them, and {base} has parted from origin there.",
            consequence="what they change is in this checkout alone.",
            proposal="close, where a run of another slice made them: it takes "
                     "origin in and pushes them itself. Push them, where they "
                     "are yours",
            provenance=f"witnessed — `git log origin/{base}..{base}`",
            labels=put_aside.LABELS)


def _tell_found(loop, fx: dict) -> None:
    """What the project's push command found across a push of the pass's that
    went out, by an exit other than 0, or by none where a stop fell while it
    ran: an entry for the operator, once a push. A run hands it to acceptance,
    and the pass has none. The pass names the entry at its end
    (`close_out_fixes.unasked`), since nobody reads the report for it by then."""
    for row in _pushes(loop, fx):
        ran = row["push"]
        if not row["pushed"] or not ran or ran["exit"] == 0:
            continue
        name, commit = Path(row["repo"]).name, row["commit"][:12]
        cut = ran.get("cut")
        ended = ("was cut off by a stop" if cut else
                 f"ended with {delivery_commands._exited(ran)}")
        headline = (f"The fixes went out to {name} at {commit}, and the command "
                    f"that pushed them {ended}")
        try:
            if find_by_headline(loop.slice_dir, "event", headline):
                continue        # followed again, or behind a stop
        except ReportError:
            pass                # `_report` says that it cannot be written
        loop._report(
            "Notable events", headline,
            f"The push is on origin. `{ran['cmd']}` looks at more than the "
            "push itself, and what it says of that is in its output alone: "
            "the fixes pass has no session that reads it.\n\nThe end of that "
            f"output:\n\n{_tail(ran['log'])}\n\nAll of it: "
            f"{ran['log']}, its files in {ran['dir']}.",
            consequence="where it names something on the stage that is still "
                        "wrong, nobody is on it.",
            proposal="close, where nothing it names is still so. Where "
                     "something is, a card for that",
            provenance=f"witnessed — `{ran['cmd']}`, "
                       + ("cut off by a stop of the pass" if cut else
                          delivery_commands._exited(ran)),
            labels=FOUND_LABELS)


# By which that entry comes to the operator (close_out_routes.py's table).
FOUND_LABELS = {"trigger": "fault", "impact": "severe", "signal": "silent"}


def _close_events(loop, fx: dict) -> None:
    """The events of the pass's failed rollouts struck, each with what became
    of it: the operator was asked about each, and nobody reads the report for
    them again."""
    last = {(row["repo"], row["commit"]): row for row in _pushes(loop, fx)}
    for eid, row in {row["event"]: last[row["repo"], row["commit"]]
                     for row in _pushes(loop, fx) if row.get("event")}.items():
        why = ("the same push, followed again, is delivered"
               if row["outcome"] == delivery_record.ALL else
               f"the operator went on over it: {row['went_on']}"
               if "went_on" in row else fx.get("reason") or "the pass is over")
        try:
            strike_entry(loop.slice_dir, eid, why, by="the run loop")
        except ReportError as e:
            loop.log(f"[fixes] {eid} not struck ({e})")


PASS = delivery_road.Road(_gate_red, _build_red, _check_hold, _ask_build)


# -- the end ----------------------------------------------------------------------

def _settle(loop, fx: dict) -> None:
    """Each repo at the end of the stage: on its base, which has what of the
    pass is on origin, on record as `landed`; the pass's branch deleted where
    nothing on it is kept there alone; and what was left out said to stand
    where a base holds it all the same. Run again after a stop it finds the
    same."""
    for rnd in delivery_record._rounds(loop)[fx["rounds_before"]:]:
        if rnd["outcome"] is None:
            delivery_rounds._over(loop, rnd, LEFT, fx.get("reason"))
    for root, info in _own_branches(loop, fx):
        base, line = info["base"], info["branch"]
        if _is(loop, root, line):
            _home(loop, root, info)
            there = _origins(loop, root, info)
            if _in(loop, root, line, *(ref for ref in (there, base) if ref)) \
                    and loop._current_branch(root) != line:
                with contextlib.suppress(Bailout):
                    loop.git("branch", "-D", line, root=root)
        if any(_in(loop, root, sha, base) for sha, _ in info.get("left", ())):
            info["stands"] = True
    for key, info in fx["repos"].items():
        info["landed"] = (loop.git("rev-parse", info["base"], root=Path(key))
                          if info["commits"] else None)
    loop._save_state()


def _home(loop, root: Path, info: dict) -> None:
    """The repo off the pass's branch, its base brought up to what is on
    origin of it. Edits somebody made there over a stop go with it, or, where
    git refuses that, are put aside."""
    base, line = info["base"], info["branch"]
    if loop._current_branch(root) == line \
            and loop._git_attempt("checkout", base, root=root)[0]:
        put_aside.tree(loop, "fixes", root)
        loop.git("checkout", base, root=root)
    _catch_up(loop, root, info)
