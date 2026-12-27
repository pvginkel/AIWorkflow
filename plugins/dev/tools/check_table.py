#!/usr/bin/env python3
"""Which of the project's checks run before a push of the slice's
(${CLAUDE_PLUGIN_ROOT}/docs/project-contract.md § Delivery): those the
`[delivery]` table names now, and beside them those it named before the slice.

Any session can edit `.aiworkflowrc`, and the driver reads it off the working
tree, so a slice could take a check off its own pushes. The table before the
slice is the one on the last commit that the primary repo's base shares with
origin and that has nothing of the slice's in it (`table_at`, `_pinned`).
Nothing nearer will do: the commit before the slice's first phase can hold an
earlier slice's edit that never went out, or one that a session of this slice
made ahead of that phase, and once somebody has pushed the primary repo, origin
has the slice's own table. It is asked for as each step lands something, so the
first time is before any push can take the slice's edit there.

**What waits unpushed in a repo carries the checks it is to be read by**
(`keep`). A slice can stop with commits on a base, held by a check among them,
and the next slice's push there takes them along, by a table that need not have
that check any more. So each run has a row in the git folder of every repo it
works in: whose it is, what of it waits there and the checks before its push. It
stands from before the run lands anything until the run is over, and after that
for as long as something of it waits, and whoever pushes that repo runs those
checks too. Whether they may push it at all is another question
(another_run.py).

A slice may still retire a check on purpose, with the script it runs. That
check then cannot run, so the stop on it offers `Retire it`, which the driver
reads in the stop's document itself and takes from a person alone. And whoever
changed the table, the operator is told in the close-out report once it is out.

The rest of the table is as the driver read it at its start, but for a project's
first one, which the run takes up as it comes (`take_first`).

What the driver goes by is on record in state.json's `delivery`, and the fixes
pass has a `table_at` of its own in `fixes`. Everything here takes the
`RunLoop` it works for as `loop`, and reaches the driver through its methods
alone (loop_errors.py says why). Stdlib only.
"""

import json
import os
from dataclasses import replace
from pathlib import Path

import asks_checks
import asks_document
import project_config
import slice_commits
from close_out_entry import PILOT, _answered_by
from close_out_slices import _slices_root
from close_out_store import ReportError, _read_store
from close_out_text import _join
from loop_errors import Bailout
from project_config import CONFIG_NAME, Checks, ConfigError

# The answer that has a slice go out without a check. No check reads it, so it
# is offered where the table names the check no longer, and nowhere else.
RETIRE = {"label": "Retire it",
          "line": "It was taken out on purpose. This slice goes out without it, "
                  "and nothing it would have found is looked for."}
# What the stop's details say of it, for the session that takes the run up.
READ_HERE = (" The driver reads a `Retire it` in the document itself, and takes "
             "it from a person alone.")
# By which both events come to the operator (close_out_routes.py's table): a check
# that is gone says nothing of what it would have found.
LABELS = {"trigger": "fault", "impact": "severe", "signal": "silent"}
OTHERS = "a repo that the file has no entry for"
# In a repo's git folder: per run that works there or left something, its slice's
# folder, the commits of it that wait and the checks before their push.
WAITING = "aiworkflow-checks.json"


# -- the table, now and before the slice ----------------------------------------

def _own(loop) -> dict:
    """Where the commit that is held against is on record: the run's, or, while
    the fixes pass delivers, the pass's own."""
    return (loop.state.get("delivery") if loop._pass_repos is None
            else loop.state["fixes"]) or {}


def _base(loop) -> str:
    return loop._base_branch(loop.repo_root)


def config(loop) -> project_config.ProjectConfig:
    """The project's file as the tree has it now. The driver reads the rest of
    it once, as it starts; by then it has taken origin in since, and with it a
    check that somebody else's slice retired. One that does not load is no
    reason to run fewer: `_push_on` stops the run on it before a push."""
    try:
        return project_config.load(loop.repo_root)
    except ConfigError:
        return loop.cfg


# What a table's commands rest on elsewhere in the file, which the run has from
# the driver's start: a delivery takes origin in first and pushes under the
# lease, and with no `follow` a project with `test_phase` on is delivered by
# the acceptance session.
RESTS_ON = {"take_origin": "`take_origin`", "devlock_lease": "`lease`",
            "test_phase": "`[test_phase] enabled`"}


def take_first(loop) -> str | None:
    """The project's first `[delivery]` table: one that the file has gained
    since the driver started, mostly by what the run took in of origin, is the
    run's from here on, as it would be a resume's. Why it is not gone by, where
    what it rests on (`RESTS_ON`) is not as the driver started with it, and None
    where there is nothing to say. A table that was there at the start stays as
    it was read then."""
    def named(cfg) -> bool:
        return bool(cfg.delivery or cfg.delivery_others)

    now = config(loop)
    if named(loop.cfg) or not named(now):
        return None
    other = [said for key, said in RESTS_ON.items()
             if getattr(now, key) != getattr(loop.cfg, key)]
    if other:
        return (f"`{CONFIG_NAME}` gained its `[delivery]` table after this "
                f"driver started, and its {_join(other)} "
                f"{'is' if len(other) == 1 else 'are'} not what the driver "
                "started with: the table holds from the driver's next start on")
    loop._cfg = replace(loop.cfg, delivery=now.delivery,
                        delivery_others=now.delivery_others)
    loop.log(f"[delivery] `{CONFIG_NAME}` gained its `[delivery]` table since "
             "this driver started: the run goes by it from here on")
    return None


def _parsed(loop, sha: str) -> Checks:
    home = loop.repo_root
    if not loop.git_ok("cat-file", "-e", f"{sha}:{CONFIG_NAME}", root=home):
        raise ConfigError(f"there is no {CONFIG_NAME} at {sha[:12]}")
    return project_config.checks_in(
        loop.git_raw("show", f"{sha}:{CONFIG_NAME}", root=home), home,
        Path(f"{CONFIG_NAME} at {sha[:12]}"))


def _reads(loop, sha: str) -> bool:
    try:
        _parsed(loop, sha)
    except ConfigError:
        return False
    return True


def _named(loop, sha: str | None) -> Checks:
    """The checks that the table names at the commit `sha`, or, where the file
    does not read there, at the last commit before it where it did: origin can
    bring in a broken file, which nobody can mend in a commit that is out.
    Which one was taken instead is on record (`table_read`) and said once; none
    at all is a project that had no table."""
    if sha is None:
        return Checks()
    instead = loop.state["delivery"].get("table_read") or {}
    if sha not in instead:
        try:
            return _parsed(loop, sha)
        except ConfigError as e:
            why = str(e)
        last = next((older for older in loop.git(
            "log", "--format=%H", sha, "--", CONFIG_NAME, root=loop.repo_root,
            check=False).split() if _reads(loop, older)), None)
        loop.state["delivery"]["table_read"] = instead = {**instead, sha: last}
        loop._save_state()
        loop.log(f"[delivery] {why}. The checks before a push that it had are "
                 + (f"read at {last[:12]}, the last commit before it where the "
                    "file reads" if last else
                    "taken for none, since the file reads at no commit before "
                    "it either: those it names now are all that run"))
    return Checks() if instead[sha] is None else _parsed(loop, instead[sha])


def _pinned(loop) -> str | None:
    """The commit whose table is the one before the slice, or before the fixes
    pass's own commits: the last one that the base shares with origin, as the
    driver first asks. It follows what comes in of origin, whoever brought it, so
    that a check that somebody else's slice retired is retired here too, and one
    that they added holds here though a conflict in the file was settled without
    it. Not past a commit of the slice's own, whose table that may be."""
    held, home, base = _own(loop), loop.repo_root, _base(loop)
    at = held.get("table_at")
    if "table_at" in held and at is None:
        return None
    now = loop.git(
        "merge-base", f"refs/remotes/origin/{base}",
        f"refs/heads/{loop._line(home, base)}", root=home, check=False) or None
    lost = at and not loop.git_ok("cat-file", "-e", f"{at}^{{commit}}",
                                  root=home)
    if at and not lost:
        now = _came(loop, home, at, now) if now not in (None, at) else at
        if now == at:
            return at
    elif now and (start := loop._slice_start(home)) and loop.git_ok(
            "merge-base", "--is-ancestor", start, now, root=home):
        # a run of an older record, some of whose commits are out by now
        now = start
    held["table_at"] = now
    loop._save_state()
    if lost:
        loop.log(f"[delivery] {at[:12]}, whose table the checks before a push "
                 f"were held against, is not in {home} any more")
    if lost or now is None:
        loop.log("[delivery] the checks before a push are held against "
                 + (f"the table at {now[:12]} from here on" if now else
                    f"no table: {base} in {home.name} shares no commit with "
                    "origin, so those the file names now are all that run"))
    return now


def _came(loop, home: Path, at: str, now: str) -> str:
    """The last commit of origin's over `at`, up to `now`, that has nothing of
    the slice's below it, `at` where there is none. What the driver pushed is the
    slice's, though no record may name each commit of it, and what somebody else
    pushed out of this checkout since the run began may be: a commit of the
    slice's that was made anew to clear a hold is on no record."""
    came = loop.git("rev-list", f"{at}..{now}", root=home, check=False).split()
    ours = slice_commits.mine(loop, home, came) | (
        slice_commits.sent(loop, home, _base(loop)) & set(came))
    for rnd in loop.state["delivery"]["rounds"]:
        for row in rnd["pushes"]:
            if row["pushed"] and "by" not in row \
                    and loop._is_primary(Path(row["repo"])):
                ours |= set(loop.git(
                    "rev-list", row["commit"],
                    *([f"^{row['from']}"] if row["from"] else []), root=home,
                    check=False).split())
    for sha in came if ours else came[:1]:
        if not ours or ours.isdisjoint(loop.git(
                "rev-list", f"{at}..{sha}", root=home).split()):
            return sha
    return at


def _taken_off(loop, root: Path) -> list[str]:
    """What the slice took off its own pushes of `root`, which the fixes pass
    still runs: its own commits stand on the slice's table. Told apart by where
    the run last asked (`table_left`), since a check that a later slice retired
    is no concern of these fixes. A run of an older plugin left neither."""
    record = loop.state["delivery"]
    if not record.get("table_at") or not record.get("table_left"):
        return []
    left = _named(loop, record["table_left"]).of(root)
    return [cmd for cmd in _named(loop, record["table_at"]).of(root)
            if cmd not in left]


def _leaves(loop) -> None:
    """Where the primary repo's base stands as the run asks, for its fixes pass
    (`_taken_off`)."""
    record = loop.state["delivery"]
    now = loop.git("rev-parse", f"refs/heads/{_base(loop)}",
                   root=loop.repo_root)
    if record.get("table_left") != now:
        record["table_left"] = now
        loop._save_state()


def _names(loop, root: Path) -> list[str]:
    """The checks that the file names for `root` now: as the tree has it, and as
    the base's last commit does, which is what later slices go by."""
    try:
        held = _parsed(loop, loop.git("rev-parse", "refs/heads/" + loop._line(
            loop.repo_root, _base(loop)), root=loop.repo_root)).of(root)
    except ConfigError:
        held = []
    return [*config(loop).delivery_for(root).before, *held]


def _retired(loop, root: Path) -> set[str]:
    """The checks that a person's answer retired before the pushes of
    `root`."""
    return {row["cmd"] for row in loop.state["delivery"].get("retired") or ()
            if row["repo"] == str(root)}


def _of_the_slice(loop, root: Path) -> list[str]:
    """The checks before a push of the slice's commits in `root`: those the
    table had before the slice, but what an answer retired, then what the file
    names now, which nothing passes but the check itself."""
    old = _named(loop, _pinned(loop)).of(root)
    if loop._pass_repos is None:
        _leaves(loop)
    else:
        old = [*_taken_off(loop, root), *old]
    gone = _retired(loop, root)
    return list(dict.fromkeys([*(cmd for cmd in old if cmd not in gone),
                               *_names(loop, root)]))


def before(loop, root: Path) -> list[str]:
    """The checks before a push of `root`, each once: those of what other slices
    left waiting there (`keep`), then the slice's own."""
    gone = _retired(loop, root)
    return list(dict.fromkeys([
        *(cmd for cmds in _waiting(loop, root).values() for cmd in cmds
          if cmd not in gone), *_of_the_slice(loop, root)]))


def by_hand(loop, root: Path) -> list[str]:
    """The checks before a push of `root` that somebody makes by hand (by_hand.py):
    those of `before`. In a repo that is none of the run's, whose base the run
    has nowhere, those of what other slices left there by their own last word,
    and none where that does not read, since the run pushes nothing there that
    it would have to be held for."""
    if str(root) in loop.state["bases"]:
        return before(loop, root)
    try:
        left = _read_waiting(loop, root)
    except Bailout:
        left = {}
    return list(dict.fromkeys([
        *(cmd for name, row in left.items() if row["commits"] and name != run_name(loop)
          for cmd in row["checks"]), *_of_the_slice(loop, root)]))


# -- what waits in a repo -------------------------------------------------------

def _beside(loop, root: Path) -> Path:
    return (Path(root) / loop.git("rev-parse", "--git-common-dir", root=root)
            ).resolve() / WAITING


def _read_waiting(loop, root: Path) -> dict[str, dict]:
    """The file's rows: {a run, by its slice and when it began: its slice's
    folder (`slice`), the `commits` of it that wait on the base and the `checks`
    before their push}."""
    at = _beside(loop, root)
    try:
        rows = json.loads(at.read_text(encoding="utf-8"))
        if not all(isinstance(row[key], list) for row in rows.values()
                   for key in ("commits", "checks")):
            raise ValueError("its rows have no `commits` and `checks`")
        return rows
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as e:
        raise Bailout("blocked", details=(
            f"{at} does not read ({e}). It has the checks by which commits that "
            f"wait in {root} are read before they go out, so nothing goes out "
            "there without it. Put it right by hand, or delete it once nothing "
            "on that base waits for a push, then resume.")) from None


def run_name(loop) -> str:
    """This run in that file. A slice that is run anew is another run, which
    has what the one before it left there to carry out as anybody's."""
    return f"{loop.slice_name} {loop.state.get('created_at') or ''}".strip()


def folder(loop, name: str, row: dict) -> Path | None:
    """The slice folder of the run `name`, wherever it moved as its slice
    closed. None where it is gone."""
    at = Path(row.get("slice") or loop.slice_dir.with_name(name.split()[0]))
    home = _slices_root(at)
    return next((path for path in (at, *(
        home.glob(f"*/{at.name}") if home else ())) if path.is_dir()), None)


def record(loop, name: str, row: dict) -> dict | None:
    """The state of the run `name` as its folder has it, None where that is
    gone, or is another run's of the same slice by now."""
    at = folder(loop, name, row)
    try:
        state = json.loads((at / "state.json").read_text(encoding="utf-8"))
        return state if name == f"{at.name} {state.get('created_at') or ''}" \
            .strip() else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def _on_base(loop, root: Path) -> list[str]:
    """The commits that the base of `root` holds and origin lacks."""
    base = loop._base_branch(root)
    there = f"refs/remotes/origin/{base}"
    return loop.git("rev-list", f"refs/heads/{base}", *(
        [f"^{there}"] if loop.git_ok("rev-parse", "--verify", "--quiet", there,
                                     root=root) else []), root=root).split()


def others(loop, root: Path) -> dict[str, tuple[dict, set[str]]]:
    """{another run: (its row, those of its commits that wait on the base of
    `root`, whatever sha a rebase gave them)}."""
    rows = {name: row for name, row in _read_waiting(loop, root).items()
            if name != run_name(loop)}
    left = _on_base(loop, root) if rows else []
    return {name: (row, slice_commits.same(loop, root, row["commits"], left))
            for name, row in rows.items()}


def _waiting(loop, root: Path) -> dict[str, list[str]]:
    """{another run: the checks before a push of what it left waiting in
    `root`}. In a repo that sessions share, where others' commits come the whole
    time, while one of its own waits. In any other, while the run is not over,
    also where anything waits that no session of this one reported: what was
    left can have been amended or squashed since, to clear a hold as a rule, and
    a session that was cut short can have committed what nobody wrote down. The
    fixes pass takes nothing of a base along (fixes_delivery.py), but in such a
    repo."""
    if loop._pass_repos is not None and not loop._is_shared(root):
        return {}
    out, rows = {}, others(loop, root)
    strange = bool(rows) and not loop._is_shared(root) and bool(
        set(left := _on_base(loop, root)) - slice_commits.mine(
            loop, root, left, found=False))
    for name, (row, waits) in rows.items():
        state = record(loop, name, row) or {}
        if waits or (strange and state.get("run_phase") != "done" and (
                row["commits"] or state.get("in_flight"))):
            out[name] = row["checks"]
    return out


def keep(loop, root: Path, landing: dict | None = None) -> None:
    """This run's row beside `root`, from before it lands anything there until
    it is over, and then while something of it waits for a push; and what other
    runs have there, by the same rule. Its commits are those on the base that
    are on its record and in no other's row, with what a merge is about to put
    there (`landing`), since a kill can fall behind that."""
    if loop._pass_repos is not None:
        return
    held, name, pushes = (_read_waiting(loop, root), run_name(loop),
                          config(loop).push)
    rows, theirs = {}, set()
    for other, (row, waits) in others(loop, root).items():
        state = record(loop, other, row)
        theirs |= waits
        if state and state.get("run_phase") != "done" or waits and pushes:
            rows[other] = row
    left = _on_base(loop, root)
    ours = slice_commits.mine(loop, root, left) - theirs
    mine = [sha for sha in left if sha in ours] + (loop.git(
        "rev-list", landing["head"], f"^{landing['base']}", root=root,
        check=False).split() if landing else [])
    if mine and pushes or loop.state.get("run_phase") != "done":
        rows[name] = {"slice": str(loop.slice_dir), "commits": mine,
                      "checks": _of_the_slice(loop, root)}
    if rows == held:
        return
    at = _beside(loop, root)
    if not rows:
        at.unlink(missing_ok=True)
        return
    new = at.with_name(f"{at.name}.{os.getpid()}")
    new.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    new.replace(at)


def unread(loop, root: Path) -> str | None:
    """Why a push of `root` goes out with no check of the project's, None where
    one reads it."""
    why = config(loop).unchecked(root)
    return why if why and not before(loop, root) else None


# -- the stop on a check that the file no longer names --------------------------

def dropped(loop, root: Path, cmd: str) -> str:
    """What the stop on a check says of one that the file names no longer for
    `root`, with which answer fits what the check printed; empty for any
    other."""
    if cmd in _names(loop, root):
        return ""
    whose = ("the delivery of these fixes" if loop._pass_repos is not None
             and cmd in _named(loop, _pinned(loop)).of(root)
             else "this slice's delivery")
    left = [name.split()[0] for name, cmds in _waiting(loop, root).items()
            if cmd in cmds]
    return (
        f"This check is no longer in `{CONFIG_NAME}` for {root.name}. "
        + ("It was in the file on "
           f"origin as {whose} began, and a slice takes no check off its own "
           "pushes, those of its fixes included, so the driver still runs it. "
           if cmd in _of_the_slice(loop, root) else
           f"{_join(list(dict.fromkeys(left)))} left commits there that never "
           "went out, and they "
           "were to be read by it. This push takes them along, so the driver "
           "runs it for them. ")
        + "Later slices go by what the file says.\n\n"
        + _said_before(loop, cmd)
        + "I recommend clearing it. Which answer fits is in the output "
        "below:\n\n"
        "- **It found something that must not go out.** Clear it: that has to "
        "come out of the commit that has it, since a later commit leaves it in "
        "the history, and the driver rewrites no merged history.\n"
        "- **It could not run, or found nothing that has to stay back, and it "
        f"was meant to go.** Retire it for {root.name}: nobody but you can. "
        "Where it holds another repo too, you are asked there.\n"
        "- **It was not meant to go.** Clear it: its line goes back into "
        f"`{CONFIG_NAME}`, and what it runs to where the check takes it from, "
        "this tree or origin.\n\n")


def about(root: Path, cmd: str, gone: str) -> dict:
    """What a stop on a check is about, for the stop's own record, `gone` what
    `dropped` said of it. On no other record: a driver that is killed before
    the stop is on record has asked nobody."""
    return {"repo": str(root), "cmd": cmd, "retire": bool(gone)}


def last_stop(loop, reason: str) -> dict:
    """The last stop for `reason`, the run's or the pass's, as it is on
    record."""
    stops = (loop.state.get("bailouts") if loop._pass_repos is None
             else loop.state["fixes"].get("stops")) or ()
    return next((stop for stop in reversed(stops)
                 if stop.get("reason") == reason), {})


def answers(loop, stop: dict) -> dict[str, dict]:
    """The answer lines of each ask in the document that `stop` put, by the
    ask's id. A document that cannot be read has no answer, and the stop's
    record says so (`unread`)."""
    if not stop.get("document"):
        return {}
    doc, why, blocks = loop._moved_with_the_slice(stop["document"]), None, {}
    try:
        blocks = asks_document.read_back(doc.read_text(encoding="utf-8"))
    except (OSError, ValueError, asks_checks.AskError) as e:
        why = " ".join(str(e).split())
    if stop.get("unread") != why:
        stop["unread"] = why
        loop._save_state()
        loop.log(f"[delivery] {doc} does not read, so no answer is taken from "
                 f"it: {why}" if why else f"[delivery] {doc} reads again")
    return {bid: block["lines"] for bid, block in blocks.items()}


def _retires(loop, stop: dict) -> tuple[str, dict] | None:
    """(who answered `Retire it`, the answer's lines) in the document that
    `stop` put, None where it holds no such answer or offered none."""
    if not (stop.get("about") or {}).get("retire"):
        return None
    return next(((_answered_by(lines), lines)
                 for lines in answers(loop, stop).values()
                 if lines.get("answer") == RETIRE["label"]), None)


def _said_before(loop, cmd: str) -> str:
    """Why a stop on this very check was put again behind an answer that did
    not count."""
    stop = last_stop(loop, "delivery_hold")
    if (stop.get("about") or {}).get("cmd") != cmd:
        return ""
    said = _retires(loop, stop)
    if said and said[0] == PILOT:
        return ("**This is asked again because Pilot answered it.** The last "
                f"stop on this check was answered `{RETIRE['label']}` by Pilot, "
                "and only a person's answer retires a check.\n\n")
    if stop.get("unread"):
        return ("**This is asked again because the last answer did not read.** "
                f"`{Path(stop['document']).name}` could not be read back, and "
                "log.txt says why.\n\n")
    return ""


def taken_up(loop) -> None:
    """What a stop on a check was answered, before any check runs: one that a
    person retired is on record (`retired`) and runs no more for this slice in
    the repo they were asked about. In any other it holds, and they are asked
    there: what it would find in that one nobody has looked at. Then the
    operator is told."""
    stop = last_stop(loop, "delivery_hold")
    said, record = _retires(loop, stop), loop.state["delivery"]
    if said and said[0] != PILOT:
        (who, lines), of = said, stop["about"]
        if of["cmd"] not in _retired(loop, Path(of["repo"])):
            record.setdefault("retired", []).append({
                "cmd": of["cmd"], "repo": of["repo"], "by": who,
                "at": lines.get("at"),
                "document": Path(stop["document"]).name, "event": None})
            loop._save_state()
            loop.log(f"[delivery] `{of['cmd']}` is retired, on {who}'s answer "
                     f"in {Path(stop['document']).name}: it is not run again "
                     f"before this slice's pushes of {Path(of['repo']).name}")
    tell(loop)


# -- what the operator is told --------------------------------------------------

def tell(loop) -> None:
    """The events of a table that changed: one for all the checks that are gone
    from the file, or are another command there, once a push of the primary repo
    took that out, and one for each check that an answer retired. Each is
    entered once, however often a stop falls. A slice that went out clean with
    the old check says nothing by itself, and the next one goes out unread."""
    if loop._pass_repos is None and "table_at" in _own(loop):
        _leaves(loop)
    for row in loop.state["delivery"].get("retired") or ():
        if row["event"] is None:
            _tell_retired(loop, row["cmd"], row)
    out, at = _out(loop), _own(loop).get("table_at")
    if out and at:
        _tell_changed(loop, out, _named(loop, at), _named(loop, out))


def _out(loop) -> str | None:
    """The last commit of the primary repo that a push of the run's, or of the
    pass's, took to origin, None before one is out. An acceptance session that
    delivers makes its pushes on no record of the driver's: there it is the
    base, once origin has all that the driver saw unpushed in it."""
    record = loop.state["delivery"]
    rounds = record["rounds"]
    if loop._pass_repos is not None:
        rounds = rounds[loop.state["fixes"].get("rounds_before", 0):]
    out = [row["commit"] for rnd in rounds for row in rnd["pushes"]
           if row["pushed"] and loop._is_primary(Path(row["repo"]))]
    if out or loop._pass_repos is not None or not any(
            loop._is_primary(Path(key)) for key in record["unsettled"]):
        return out[-1] if out else None
    home, base = loop.repo_root, _base(loop)
    return (loop.git("rev-parse", f"refs/heads/{base}", root=home)
            if loop.git_ok("merge-base", "--is-ancestor", f"refs/heads/{base}",
                           f"refs/remotes/origin/{base}", root=home) else None)


def _tell_changed(loop, out: str, was: Checks, now: Checks) -> None:
    record, name = loop.state["delivery"], loop.repo_root.name
    told = record.get("table_told") or []
    roots = dict.fromkeys(e.root for e in (*was.entries, *now.entries))
    rows, new, how = [], [], {}
    for who, key, had, has in [
            *((root.name, str(root), was.of(root), now.of(root))
              for root in roots),
            (OTHERS, "others", was.others, now.others)]:
        # told by its own event, where an answer retired it there
        gone = [cmd for cmd in had if cmd not in has
                and [key, cmd] not in [[row["repo"], row["cmd"]] for row in
                                       record.get("retired") or ()]
                and [key, cmd] not in told]
        if not gone:
            continue
        instead = [cmd for cmd in has if cmd not in had]
        how[who] = bool(instead)
        new += [[key, cmd] for cmd in gone]
        rows.append(f"- before a push of {who}: {_quoted(gone)}, "
                    + (f"changed to {_quoted(instead)}" if instead else
                       "taken out"))
    if not rows:
        return
    fate = ("with another check than they had" if all(how.values()) else
            "without a check they had, or with another"
            if any(how.values()) else "without a check they had")
    if _entered(loop, rows) or loop._report(
            "Notable events",
            f"From the next slice on, pushes of {_join(list(how))} go out "
            f"{fate}",
            f"`{CONFIG_NAME}` on origin, since the push of `{out[:12]}` in "
            f"{name}, no longer names what it named before:\n\n"
            + "\n".join(rows)
            + "\n\nEach is still run before this slice's own pushes, those of "
            "its fixes included, unless an answer retires it, which has an "
            "event of its own.",
            consequence="what such a check would have found goes out with a "
                        "later slice, and nothing says so. A push cannot be "
                        "taken back.",
            proposal="close, where the change was meant. Where it was not, its "
                     f"line goes back into `{CONFIG_NAME}` before the next "
                     "slice",
            provenance=f"witnessed — `{CONFIG_NAME}` in {name} at "
                       f"{out[:12]}, held against the one before it",
            labels=LABELS):
        record["table_told"] = told + new
        loop._save_state()


def _tell_retired(loop, cmd: str, row: dict) -> None:
    repo = Path(row["repo"]).name
    rows = [f"- the check: {_quoted([cmd])}",
            f"- the answer: `{RETIRE['label']}`, by {row['by']}"
            + (f", {row['at']}" if row["at"] else "")
            + f", in asks/{row['document']}"]
    if eid := _entered(loop, rows) or loop._report(
            "Notable events",
            f"A check that held {repo}'s push was retired on an answer, and "
            "this slice goes out without it",
            f"`{CONFIG_NAME}` no longer names the check, and it held a push of "
            "this slice's all the same, since the file named it before:\n\n"
            + "\n".join(rows)
            + f"\n\nIt is not run again before this slice's pushes of {repo}, "
            "those of its fixes included. Before one of another repo it is.",
            consequence="what it would have found in this slice's commits is "
                        "not looked for, and a push cannot be taken back.",
            proposal="close, where that answer is yours",
            provenance=f"witnessed — the answer in asks/{row['document']}",
            labels=LABELS):
        row["event"] = eid
        loop._save_state()


def _quoted(cmds) -> str:
    return _join([f"`{' '.join(cmd.split())}`" for cmd in cmds])


def _entered(loop, rows: list[str]) -> str | None:
    """The entry that has all of `rows` already: a stop can fall between an
    entry and the record of it."""
    try:
        return next((entry["id"] for entry in
                     _read_store(loop.slice_dir)["entries"]
                     if set(rows) <= set(entry.get("body") or ())), None)
    except ReportError:
        return None             # `_report` says that it cannot be written

