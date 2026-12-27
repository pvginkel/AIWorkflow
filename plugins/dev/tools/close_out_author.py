#!/usr/bin/env python3
"""The verbs an author writes with, `append`, `note`, `amend`, `restate` and `propose`, as the
command takes them: the arguments read, the text checked, and the call that writes.

`append`, `amend`, `note` and `propose` refuse an author's text that cites a line by its
number outside a fenced block, or holds there, outside a backtick span, a quote with an
escaped double quote or ending in an opening parenthesis or quote mark
(`asks_checks.citation_problems`; the rule is `docs/spec-tree.md` § Citing a line), and
`restate` does too; `append`, `amend` and `propose` refuse a proposal longer than
`asks_checks.PROPOSAL_MAX` once its lines are joined (`asks_checks.proposal_problems`), and
one that names a phase of the running slice — one with a state.json — that has not run yet
(`pending` there, or not yet in it, and not stamped `✅ DONE` in plan.md), unless the entry
is `for` another slice: a fix wanted from that phase goes into its section of plan.md. A
check whose repo is no existing directory, and a strike's commit that no repository has, are
refused here too. The functions the loops call check none of these, since a driver's text
quotes tool output. Stdlib only.
"""

import contextlib
import json
import re
import sys
from pathlib import Path

import asks_checks
import checks
import project_config
from close_out_edits import _passage_texts, _replaced, add_note, amend_entry, replace_note
from close_out_labels import FOR_CLEAR, LABELS, check_labels, effective_labels, normalise_for
from close_out_rulings import _git_check
from close_out_slices import _slices_root
from close_out_store import (
    ReportError,
    _find,
    _kind_of,
    _read_store,
    _set_ask_fields,
    append_entry,
    author_problems,
)
from close_out_text import _collapse, _join
from close_out_worklist import operators_word
from close_out_wrap_up import leave_entry, propose_entry, restate_entry
from plan_phases import PHASE_RE


def _labels_from(args) -> dict:
    return {label: getattr(args, f"label_{label.replace('-', '_')}")
            for label in LABELS
            if getattr(args, f"label_{label.replace('-', '_')}", None) is not None}


def _options_from(args) -> list | None:
    if args.option is None:
        return None
    for tokens in args.option:
        if len(tokens) > 2:
            raise ReportError(f"--option takes a label and one line, not {len(tokens)} "
                              f"words: quote each — {tokens!r}")
    return [tuple(tokens) for tokens in args.option]


def _check_of(args) -> str | None:
    """`--check`, repeated, as the one value the entry keeps: the checks
    joined by `; `; None when not given, and empty to remove it."""
    given = getattr(args, "check", None)
    return None if given is None else checks.join(given)


def _stdin_or(value: str) -> str:
    return sys.stdin.read() if value == "-" else value


def _citations(args, body: str | None) -> list[str]:
    """An author's text, as `append` and `amend` take it, where it cites a
    line by its number (`asks_checks.citation_problems`, the rule
    `docs/spec-tree.md` § Citing a line); a field not given is not checked.
    The loops' path is not checked: a driver's text quotes tool output."""
    return asks_checks._cli_citations({
        "--headline": args.headline, "--body": body, "--consequence": args.consequence,
        "--proposal": args.proposal, "an --option": args.option})


def _refuse_citations(what: str, text: str) -> str:
    """`text` as given, refused where it cites a line by its number."""
    found = asks_checks.citation_problems(text, what)
    if found:
        raise ReportError("\n".join(found))
    return text


def _replace_citations(entry: dict, fields: dict) -> list[str]:
    """The citations a `--replace` brings into the fields it changes
    (`_replaced`), read in place, so that a fence round the passage counts;
    one the field held before is left, as an amend is checked on what it
    changes. The provenance and the check are not read, as `_citations`
    reads neither."""
    changed = {**entry, **{k: v for k, v in fields.items() if k != "provenance"}}
    if "body" in fields:
        changed["body"] = fields["body"].split("\n")
    was = _passage_texts(entry)
    found: list[str] = []
    for key, text in _passage_texts(changed).items():
        if key != ("check",):
            had = asks_checks.citation_problems(was.get(key), "--replace")
            found += [f for f in asks_checks.citation_problems(text, "--replace") if f not in had]
    return found


def _run_repo(slice_dir: Path | str) -> Path | None:
    """The repo the slice's run starts from, which the repo of a check
    resolves against, found from where the slice folder is: the checkout
    beside the spec repo whose `.aiworkflowrc` names that spec repo, since an
    author's shell may stand in the spec repo or in a phase's worktree. Where
    several name it, the one this process stands in, else the first — each
    has the same siblings. Without one, the checkout this process stands in;
    None outside any."""
    cwd = Path.cwd()
    here = next((p for p in (cwd, *cwd.parents) if (p / ".git").exists()), None)
    slices = _slices_root(slice_dir)
    named: list[Path] = []
    if slices is not None:
        spec = slices.parent
        for rc in sorted(spec.parent.glob(f"*/{project_config.CONFIG_NAME}")):
            with contextlib.suppress(project_config.ConfigError, OSError):
                repo = project_config.load(rc.parent).spec_repo
                if repo is not None and repo.resolve() == spec:
                    named.append(rc.parent)
    return here if here in named or not named else named[0]


def _check_repos(slice_dir: Path | str, check: str | None) -> list[str]:
    """A `--check` as `append` and `amend` take it, where the repo of a
    `file` or `origin` check is no existing directory: it could never hold,
    and the run would stop as if the fact were missing (AIWF-324). A check
    not given is not looked at: an entry's own may have been written where
    the repo was there."""
    root = _run_repo(slice_dir) if check else None
    return [] if root is None else [f"--check: {fault}"
                                    for fault in checks.repo_problems(check, root)]


def _check_commit(slice_dir: Path | str, commit: str | None) -> None:
    """Refuse a `strike --commit` that no repository has, or that names no
    commit by its hash: it would close an entry on work nobody can look up.
    Each hash in it counts, since a fix can be two commits and stand beside its
    repository's name. The repositories are those of the run
    (state.json's `bases`), the spec repo, and every checkout beside one of
    them, since a slice elsewhere may have resolved the entry; without a run
    nothing says where to look. A commit a rebase has rewritten since passes,
    its object being there still."""
    if not _collapse(commit):
        return
    try:
        bases = json.loads((Path(slice_dir) / "state.json").read_text())["bases"]
    except (OSError, ValueError, KeyError, TypeError):
        return
    mine = [Path(root) for root in bases or () if (Path(root) / ".git").exists()]
    if not mine:
        return
    beside = [folder for where in dict.fromkeys(root.parent for root in mine)
              for folder in sorted(where.iterdir()) if (folder / ".git").exists()]
    named = re.findall(r"(?<!\w)[0-9a-fA-F]{7,40}(?!\w)", commit)
    lost = [sha for sha in named if not any(
        _git_check(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0
        for root in dict.fromkeys([*mine, slice_dir, *beside]))]
    if lost or not named:
        raise ReportError(
            f"--commit {_join(lost) if lost else commit}: "
            + (f"no commit of {_join([root.name for root in mine])} or of a repository "
               "beside them" if lost else "no commit's hash, of seven characters or more")
            + " — name the one that resolved the entry as `git log` has it, or strike "
              "without --commit where no commit did")


# A phase id named as a whole token: `P4`, `P4's`, `(P4)` name P4; `P40`,
# `P4a` and `PilotApp` do not.
_PHASE_TOKEN_RE = re.compile(r"(?<!\w)P([A-Za-z0-9]+)(?!\w)")


def _unrun_phases(slice_dir: Path | str) -> set[str] | None:
    """The phase ids of plan.md, spelled as the plan spells them, that the
    running slice has not run yet: no `✅ DONE` stamp on the heading, and
    `pending` in state.json — or not in it yet, since the run loop creates a
    phase's state when it reaches it. None without a readable state.json:
    the plan loop, before any run."""
    folder = Path(slice_dir)
    try:
        state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(state, dict):
        return None
    phases = state.get("phases")
    if not isinstance(phases, dict):
        phases = {}
    try:
        plan = (folder / "plan.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    stamped: dict[str, bool] = {}
    for line in plan.split("\n"):
        m = PHASE_RE.match(line)
        if m:
            done = bool(re.search(r"✅\s*DONE\b", m.group(2)))
            stamped[m.group(1)] = stamped.get(m.group(1), False) or done
    unrun = set()
    for pid, done in stamped.items():
        ps = phases.get(pid)
        status = (ps.get("status") if isinstance(ps, dict) else None) or "pending"
        if not done and status == "pending":
            unrun.add(pid)
    return unrun


def unrun_phase_problems(slice_dir: Path | str, text: str | None, what: str,
                         for_label: str | None) -> list[str]:
    """Where a proposal names a phase of the running slice that has not run
    yet (`_unrun_phases`), one line per phase: nothing carries a proposal
    into a phase, so the fix wanted from it goes into its section of
    plan.md. An entry `for` another slice is not checked. The CLI's check
    only — the loops' text is not checked."""
    target = str(for_label or "").strip()
    if target and target.lower() != FOR_CLEAR:
        return []
    unrun = _unrun_phases(slice_dir)
    if not unrun:
        return []
    named = dict.fromkeys(m.group(1) for m in _PHASE_TOKEN_RE.finditer(text or ""))
    return [f"{what} names {p}, a phase of this run that has not run yet, and a "
            f"proposal never reaches a phase: write the fix you want from {p} into "
            f"{p}'s section of plan.md, in place, where its writer reads it, and give "
            f"the entry a proposal that leaves {p} out"
            for p in (f"P{pid}" for pid in named if pid in unrun)]


def _stored_for(slice_dir: Path, eid: str) -> tuple[bool, str | None]:
    """Whether the store holds entry `eid`, and its `for`. A missing store
    or entry is left to the command, which reports it."""
    try:
        entry = _find(_read_store(slice_dir), eid)
    except ReportError:
        return False, None
    return True, (effective_labels(entry) or {}).get("for")


def _append_cli(slice_dir: Path, args) -> str:
    if args.kind:
        kind = args.kind
    elif args.section:
        kind = _kind_of(args.section)
    else:
        raise ReportError("append needs --kind")
    labels = _labels_from(args)
    options = _options_from(args)
    body = _stdin_or(args.body)
    candidate = {"kind": kind, "headline": args.headline, "proposal": args.proposal}
    _set_ask_fields(candidate, options, args.recommend, _check_of(args), args.due)
    errors = check_labels(kind, labels, args.consequence, slice_dir)
    errors += author_problems(candidate)
    errors += _check_repos(slice_dir, _check_of(args))
    errors += _citations(args, body)
    errors += asks_checks.proposal_problems(_collapse(args.proposal), "--proposal")
    errors += unrun_phase_problems(slice_dir, args.proposal, "--proposal",
                                   labels.get("for"))
    if errors:
        raise ReportError("\n".join(errors))
    labels = normalise_for(labels, slice_dir)
    return append_entry(slice_dir, kind, args.headline, body,
                        consequence=args.consequence, provenance=args.provenance,
                        severity=args.severity, labels=labels,
                        proposal=args.proposal, by=args.by, options=options,
                        recommend=args.recommend, check=_check_of(args), due=args.due)


def _note_cli(slice_dir: Path, args) -> str:
    text = _stdin_or(args.text)
    # The operator's answer is theirs, whatever stands in it.
    if not operators_word({"by": args.by}):
        _refuse_citations("the note", text)
    flag = "--clears" if args.clears else "--unsettled" if args.unsettled else None
    if flag and (args.left or args.replaces is not None):
        raise ReportError(
            f"{flag} is a note of its own: write it without --left or --replaces. An "
            "entry on the work list still gets its mark, in a call beside this one; a "
            "clearing or an unsettling note already there needs no replacing, since the "
            "last one counts")
    if args.left:
        return leave_entry(slice_dir, args.id, args.by, text, date=args.date)
    if args.replaces is not None:
        replace_note(slice_dir, args.id, args.by, text, args.replaces, date=args.date)
        return f"{args.id} noted, the note before it kept as history"
    add_note(slice_dir, args.id, args.by, text, date=args.date, clears=args.clears,
             unsettled=args.unsettled)
    if args.unsettled:
        offer = ("to stop the slice, and offered no phase that fixes it"
                 if args.unsettled == "push" else
                 "to go on, for acceptance to fail the criterion")
        return (f"{args.id} noted, unsettled for the {args.unsettled}: the operator is "
                f"recommended {offer}")
    return f"{args.id} noted" + (f", cleared for the {args.clears}" if args.clears else "")


def _amend_cli(slice_dir: Path, args) -> str:
    body = None if args.body is None else _stdin_or(args.body)
    note = _stdin_or(args.note)
    proposal, check = args.proposal, _check_of(args)
    errors = _citations(args, body) + asks_checks.citation_problems(note, "--note")
    if args.replace:
        entry = _find(_read_store(slice_dir), args.id)
        fields, _ = _replaced(entry, args.replace)
        errors += _replace_citations(entry, fields)
        proposal, check = fields.get("proposal", proposal), fields.get("check", check)
    errors += _check_repos(slice_dir, check)
    if proposal is not None:
        errors += asks_checks.proposal_problems(_collapse(proposal), "--proposal")
        given = _labels_from(args).get("for")
        found, target = ((True, given) if given is not None
                         else _stored_for(slice_dir, args.id))
        if found:
            errors += unrun_phase_problems(slice_dir, proposal, "--proposal", target)
    if errors:
        raise ReportError("\n".join(errors))
    return amend_entry(slice_dir, args.id, amended_by=args.amended_by, note=note,
                       replace=args.replace or (), date=args.date,
                       by=args.by, headline=args.headline,
                       body=body,
                       consequence=args.consequence, proposal=args.proposal,
                       provenance=args.provenance, severity=args.severity,
                       labels=_labels_from(args), options=_options_from(args),
                       recommend=args.recommend, check=_check_of(args), due=args.due)


def _restate_cli(slice_dir: Path, args) -> str:
    body = _stdin_or(args.body)
    errors = asks_checks._cli_citations({"--headline": args.headline, "--body": body,
                                         "--consequence": args.consequence})
    if errors:
        raise ReportError("\n".join(errors))
    return restate_entry(slice_dir, args.id, args.by, args.headline, body,
                         consequence=args.consequence, provenance=args.provenance,
                         date=args.date)


def _propose_cli(slice_dir: Path, args) -> str:
    text = _refuse_citations("the proposal", _stdin_or(args.text))
    errors = asks_checks.proposal_problems(_collapse(text), "the proposal")
    found, target = _stored_for(slice_dir, args.id)
    if found:
        errors += unrun_phase_problems(slice_dir, text, "the proposal", target)
    if errors:
        raise ReportError("\n".join(errors))
    return propose_entry(slice_dir, args.id, args.by, text, date=args.date, mark=args.mark)
