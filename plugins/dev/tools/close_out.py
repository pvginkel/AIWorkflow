#!/usr/bin/env python3
"""The close-out report's mechanics — the store, its verbs, the routing table, the render.

`<slice>/close-out.json` is the record every plan and run agent writes its
out-of-scope observations to (${CLAUDE_PLUGIN_ROOT}/docs/close-out.md is the
contract — the labels, the routes, who writes what; docs/close-out-template.md
the shapes). At the run's end it is rendered, once, into two files:
`close-out.md`, the document Pilot reads — one ask per entry that comes to
the operator, rendered by `asks_document.py` in the format of
`/dev:document-format` — and `close-out-record.md`, the record attached to
it. Pilot writes the answers back into close-out.md; `absorb` reads them into
the store, where the run's continuation finds each ruling, carries it out and
records what it did. Every writer goes through this tool — the shape is mechanical, the
content is judgment — and nobody edits any of the three files by hand.

This file is the command, for the agents and the skills, and what a dispatch
says about it (`dispatch_line`). What a verb does stands in a module beside
it, and the loops call those: `close_out_store.py` the store and `append`,
`close_out_labels.py` the labels, `close_out_edits.py` note, strike, amend
and relabel, `close_out_wrap_up.py` the wrap-up's own marks,
`close_out_routes.py` where an entry goes, `close_out_worklist.py` what waits
and what is owed, `close_out_document.py` the render and `show`,
`close_out_rulings.py` absorb, rule, settle and close, `close_out_fixes.py`
the fixes pass, `close_out_fold.py` the fold; `close_out_author.py` has what
the command refuses of an author's text. Under them stand `close_out_text.py`,
`close_out_slices.py` (the slice and those beside it) and `close_out_entry.py`
(an entry in words). The verbs:

  init         create the store (no entries); an existing store is never
               touched.
  labels       print the contract's `## The labels` section.
  append       add one entry with the labels its kind carries, and what its
               kind owes: an action and an improvement a proposal, a
               decision its options and the one it recommends — refused,
               naming the flag, when one is missing, belongs to another
               kind, or contradicts the Consequence line. `--check` and
               `--due` are an action's check and what an entry must land
               before; a check whose repo is no existing directory is
               refused, here and by `amend`. Prints the id: the kind's
               letter and the next number under it.
  list         the view an agent takes before it appends: per kind, ids,
               headlines and Consequence lines, struck entries marked.
  note         add a dated paragraph `<who>, <date> — <text>` to one entry;
               `--replaces` names, by a passage it alone holds, the note
               this one takes the place of, whose text stays as a history
               note; `--left` is the wrap-up's mark that it looked and
               changed nothing — refused on an entry marked a card request,
               whose mark is `propose --card`; `--clears push|test` says
               that the entry holds the push, or Acceptance, up no
               longer, for the reason the note gives, and `--unsettled
               push|test` that it does and is not one to fix first — each
               refused on a struck entry, on one not owed before that, and
               beside the others.
  strike       strike one entry, with the reason and the commit; a second
               strike replaces the first, kept as a note. `--commit` is
               refused where it names no hash, or one that no repository of
               the slice's, nor one beside them, has.
  unstrike     put an entry back whose strike does not hold: it is live
               again, and the strike stays as a history note, with who took
               it off and what shows that it does not hold. Refused on one
               the operator's word closed, and once the report is closed.
  amend        correct a live entry: each field given replaces the entry's,
               or `--replace OLD NEW` one passage of a field, checked as
               `append` checks it. A history note says who amended it
               (`--amended-by`), why (`--note`) and what stood there;
               `--by` corrects who wrote the entry. The id and the kind
               never change.
  relabel      give an entry its labels or correct them, with a note of what
               changed and why. The id never changes, not even with the kind.
               `--dry-run` prints the note and the route it would give the
               entry, and writes nothing.
  restate      give an entry the section the document shows for it — the
               heading, the body, the consequence and the provenance, in
               place of its author's, which the record keeps; a second
               restatement replaces the first, kept as a note, and keeps
               its consequence and provenance where it gives none.
  propose      give an entry its proposal, or replace it, the old one kept as
               a note; `--card` and `--word` make it the wrap-up's request
               for a card, or for the operator's word on an edit, and take a
               restated entry: the section is the card, or the edit.
  fold         append an entry verbatim — its `show`, quoted, under a line
               naming the slice, the entry and the report — to the slice it
               is `for` (or `--into`): to its slice.md while it is still
               unplanned; as a bullet to its incoming_rulings.md once its
               preparer seeded its plan.md (its requirements put, or its
               plan loop running before its first phase); refused for one
               planned or running. Stages that file; prints what records
               it after its commit: the `rule` for an entry that holds a
               ruling, its commit pushed first; the strike otherwise.
               Writes neither the store nor the report.
  worklist     what waits for the wrap-up, with what is asked of each, then
               what is owed before the push and before Acceptance;
               `--fixes`, what the fixes pass (`run_loop.py fixes`) takes:
               every entry marked `fix now` whose ruling is not carried
               out, with the ruled change.
  fix-now      mark a ruled entry as one the fixes pass makes: `--by` who
               marks it, `--change` the ruled change in the ruling's words.
               Refused on an entry with no ruling, one struck, one whose
               ruling is carried out, and on Pilot's ruling of the
               wrap-up's request for the operator's word — unless
               `--standing` quotes Pilot's note where it stands on the
               operator's standing word, or `--word asks/<n>-<slug>.md#<block>`
               names the answer in a later asks document, for such a
               request one whose `by` is a person's handle. With `--word`
               an entry that holds no ruling takes that answer as its ruling.
  show         one or more entries in full — what the document and the
               record cut short; `--card`, the card an agreed card request
               files: the section's heading, then its body.
  render       write close-out-record.md, and close-out.md through
               asks_document.py — unless Pilot wrote that one back, its
               answers in it; `--step`, `--summary` and `--context` set the
               document's own fields.
  absorb      read close-out.md, as Pilot wrote it back, into the store:
               each block's answer lines into its entry's ruling; a
               `deferred` closes the entry as Pilot's, an action's `done`
               is what was done on it.
  rule         record what the continuation did on an entry's ruling, which
               strikes it; a second rule replaces what the first recorded,
               kept as a note.
  settle       settle a criterion owed after an operator's action, once it
               has happened: its verdict and evidence written into
               verification.json in the file's own escaping, a `Settled …`
               sentence put after the rationale Acceptance wrote (in
               place of an empty one or a `Needs …` placeholder;
               `--rationale` replaces it whole), and the action that waited
               on it struck, known by its `settles` field — an action that
               settles more criteria takes a note until the last is
               settled. A criterion settled already is settled again, on a
               closed report too: the `Settled …` sentence an earlier settle
               wrote replaced, and its earlier verdict kept as a note on the
               actions that answered it.
  close        close the report once its answers are carried out: every
               live entry struck, but one whose ruling nobody carried out;
               a report closed puts its entries by fate in the slice's
               slice.json in the run records.

The store is open to every author — the appender, the reviewers, the
wrap-up — until the report is rendered at the run's end; after
it, only the continuation writes, through `absorb`, `fix-now`, `rule`,
`fold`, `settle` and `close`, and the fixes pass it starts: the wrap-up's
card requests, and the driver's record of what landed (`fixes_landed`,
`fixes_card`, `restore_wrap_up_writes`). Nothing renders on a write.

`<slice>` is the slice directory or its close-out.md — the dispatch names the
report, so the report's path is what an agent has in hand; a `.md` or `.json`
argument resolves to its directory.

Exit codes: 0 ok · 2 usage/precondition error.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import checks  # noqa: E402
from close_out_author import (  # noqa: E402
    _amend_cli,
    _append_cli,
    _check_commit,
    _labels_from,
    _note_cli,
    _propose_cli,
    _restate_cli,
    _stdin_or,
)
from close_out_document import card_view, render_report, show_view  # noqa: E402
from close_out_edits import relabel_entry, strike_entry, unstrike_entry  # noqa: E402
from close_out_fixes import WORD_REF, fix_now_entry, fixes_view  # noqa: E402
from close_out_fold import fold_entry  # noqa: E402
from close_out_labels import (  # noqa: E402
    FOR_CLEAR,
    KINDS,
    LABEL_PAIRING,
    LABELS,
    REPO_NONE,
    SEVERITIES,
    _no_repo,
    kind_labels_text,
    normalise_for,
)
from close_out_rulings import (  # noqa: E402
    SETTLE_VERDICTS,
    absorb_report,
    close_report,
    rule_entry,
    settle_criterion,
)
from close_out_store import (  # noqa: E402
    CLEARABLE,
    DUES,
    PROPOSAL_HELP,
    STORE_NAME,
    ReportError,
    init_report,
    slice_dir_of,
    store_path,
)
from close_out_text import _plural  # noqa: E402
from close_out_worklist import list_view, worklist_view  # noqa: E402

# This file, resolved — the driver runs from the installed plugin clone, so
# a dispatch that names it names the copy that will run.
TOOL_PATH = Path(__file__).resolve()

# The contract ships one level up; `labels` prints a section of it.
CONTRACT_DOC = TOOL_PATH.parents[1] / "docs" / "close-out.md"
TEMPLATE_DOC = TOOL_PATH.parents[1] / "docs" / "close-out-template.md"
LABELS_HEADING = "## The labels"

# What every dispatch carries about the report: where it is, that this tool
# is the only way to write to it, the two verbs that read it (`list`, and
# `show` for an entry in full), the labels, `append`'s arguments, and what
# does not belong in it (close-out.md § What it is). Both loops use it
# as-is; it is the one text every role is sure to read — so it names `show`,
# or a role reads the store's JSON by hand (AIWF-258).
DISPATCH_LINE = """\
The slice's close-out report is {report}, rendered from its store,
{store}, once, at the run's end. Write to it only through `python3 {tool}
<verb> {report} …` — `append`, `note`, `strike`, and `amend <id>
--amended-by <who> --note <why>`, which corrects an entry and keeps the old
text as a note: any of `append`'s flags but --kind, each replacing its
field, or `--replace <old> <new>` for one passage;{relabel_line} `list`
shows what is there (ids, headlines, Consequence lines) and `show <id>…` an
entry in full, read-only (body, notes, proposal, options) —
never edit either file by hand, and commit the store with your own commit,
staged by name. An entry carries labels that say what it is, and the tool
routes it from them: you state what you know and
what you would do (`--proposal`; a decision's `--option` lines and the one it
`--recommend`s) — never where the entry goes. `python3 {tool} labels` prints
what each label means — read it before your first append. The labels each
kind carries, every one of them, `unknown` where you cannot tell:
{kind_labels}
{label_pairing}
The verbs take:
{verb_usage}
The report is about the work; what got in your way while working, and any
improvement of the workflow itself, goes to the `fieldnotes` MCP tool
`post` instead.\
"""
# What DISPATCH_LINE says of `relabel` where a dispatch offers it (`dispatch_line(...,
# relabel=True)`) — wrapped where it falls in the paragraph.
DISPATCH_RELABEL = """ `relabel <id> --by <who> --note
<what you found>` corrects an entry's labels where you can show they are
wrong, whoever appended it: the tool routes an entry from its labels,
never from a note;"""
# What it closes on for a phase's roles once the wrap-up, which strikes what the phases
# before it resolved, has run: who strikes what is in their definitions.
DISPATCH_WRAPPED = """
The slice's wrap-up is over: an entry a phase resolves is struck by that phase's own
roles. `unstrike <id> --by <who> --reason <what shows it>` puts back one whose strike
does not hold."""


def dispatch_line(report: Path | str, *, relabel: bool = False,
                  wrapped: bool = False) -> str:
    """The report pointer a dispatch prompt carries — the path, the store,
    the tool, the labels each kind carries and how they pair, as
    `check_labels` holds them, and the arguments of three of the verbs it
    names, rendered from the parser; `amend`, whose other flags are
    `append`'s, is named with those of its own. With `relabel`, it offers
    `relabel` too, for an entry whose labels the role can show wrong, and
    gives its arguments; with `wrapped`, it says that the wrap-up is over."""
    verbs = ("append", "note", "strike") + (("relabel",) if relabel else ())
    return DISPATCH_LINE.format(report=report, store=STORE_NAME, tool=TOOL_PATH,
                                relabel_line=DISPATCH_RELABEL if relabel else "",
                                kind_labels=kind_labels_text(),
                                label_pairing=LABEL_PAIRING,
                                verb_usage=verb_usage(*verbs)
                                ) + (DISPATCH_WRAPPED if wrapped else "")


def _label_value(value: str) -> str:
    """A label value as the tool keeps it: lower-case, spaces and
    underscores as hyphens (`test gap`, `ordinary_condition`)."""
    return re.sub(r"[\s_]+", "-", value.strip().lower())


def _repo_value(value: str) -> str:
    """`--repo` as the tool keeps it: `none` in any case as REPO_NONE, a
    repository's name as given."""
    return REPO_NONE if _no_repo(value) else value


# The help strings are prompt text: `verb_usage("append", "note", "strike")`
# is rendered into every dispatch, and `relabel`'s into those that offer it.
LABEL_HELP = {
    "trigger": "what has to happen for the problem to show",
    "impact": "what is then experienced",
    "signal": "whether it then says so itself",
    "fix": "what is decided about the fix",
    "area": "sensitive: concurrency or timing, stored data, a wire contract, "
            "authentication or secrets",
    "repo": f"the repository the fix lives in, by its directory name; {REPO_NONE} for a "
            "fix or an event that lives in no repository, such as a manual act",
    "for": "the number of another slice that should take the entry — one still "
           "to run, or one the plan names that triage has not created yet, for "
           "which the operator is asked to hold it — never the slice being run; "
           "leave it out for an entry about this one. One already planned or "
           "running brings the entry to the operator, since that run never reads "
           "slice.md",
    "benefit": "improvement: who is better off",
    "felt": "improvement: when that is felt",
    "change": "improvement: whether it removes, adjusts or adds",
    "size": "improvement: what the change takes",
    "product-call": "improvement: whether it changes what a user of the product "
                    "sees or can do",
    "prevents": "improvement: the worst it would prevent",
}
LABEL_FLAG_ORDER = ("trigger", "impact", "signal", "fix", "area", "repo", "for",
                    "benefit", "felt", "change", "size", "product-call", "prevents")


def _add_label_args(p: argparse.ArgumentParser, relabel: bool = False) -> None:
    for label in LABEL_FLAG_ORDER:
        values = LABELS[label]
        help_ = LABEL_HELP[label]
        if relabel and label == "for":
            help_ += f". --for {FOR_CLEAR} clears it"
        kwargs: dict = {"dest": f"label_{label.replace('-', '_')}", "help": help_}
        if label == "repo":
            kwargs.update(metavar="NAME", type=_repo_value)
        elif values is None:
            kwargs["metavar"] = "SLICE"
        else:
            kwargs.update(choices=values, type=_label_value)
        p.add_argument(f"--{label}", **kwargs)


def _add_ask_args(p: argparse.ArgumentParser) -> None:
    """The block's flags, `append`'s and `amend`'s: one definition each."""
    p.add_argument("--option", action="append", nargs="+", metavar=("LABEL", "LINE"),
                   help="a decision's option, or an answer an action asks for: the "
                        "label, then one line saying what it is or costs; repeat it "
                        "for each — a decision puts two or more")
    p.add_argument("--recommend", metavar="LABEL",
                   help="a decision: the label of the option you would pick — required "
                        "for a decision, in place of --proposal")
    p.add_argument("--check", action="append",
                   help="an action: the fact that shows it done — `env <NAME>`, `file "
                        "<repo>:<path>`, `origin <repo> <branch>:<path> contains <text>`, "
                        "`slice <NNN> completed`, or `manual` where none captures it; "
                        "repeat it for each fact. " + checks.REPO_FORMS + ", as in `file "
                        "../PilotApp:package.json`; one that is no existing directory is "
                        "refused. Never a commit or an environment. An action owed before "
                        "the run needs one")
    p.add_argument("--due", choices=DUES, type=_label_value,
                   help="what must not happen before the entry is dealt with: the "
                        "phase's merge, the test phase, the push, or the report's "
                        "close")


def build_parser() -> tuple[argparse.ArgumentParser,
                            dict[str, argparse.ArgumentParser]]:
    """The CLI, plus its verbs by name — the second is what `verb_usage`
    renders a dispatch's verb block from, so the block and the CLI are one
    definition. `prog` is fixed: an importing script's argv[0] must not
    leak into the usage lines. Every verb's usage leads with its
    positionals (`_positionals_first`), in `--help` and error messages as
    in the dispatch block."""
    parser = argparse.ArgumentParser(prog="close_out.py",
                                     description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    slice_help = "the slice directory, or its close-out.md"
    id_help = "the entry's id, like B3"

    def verb(name: str, help_: str, entry: bool = False) -> argparse.ArgumentParser:
        # `help` is the line under the tool's own -h; `description`, the verb's -h
        p = sub.add_parser(name, help=help_, description=help_)
        p.add_argument("slice", metavar="<close-out.md>", help=slice_help)
        if entry:
            p.add_argument("id", metavar="<id>", help=id_help)
        return p

    verb("init", "create the store, if absent")

    sub.add_parser("labels", help="print what each label means")

    # `append`'s content flags, which `amend` takes too: one definition each.
    headline_help = ("one line, the claim itself — the ask, as the operator reads it: "
                     "a defect names its repo or component, an action is an "
                     "imperative, a decision asks its question, an improvement says "
                     "what it proposes")
    body_help = "entry body, or - for stdin"
    consequence_help = ("what an operator or user experiences if this stays as it is, "
                        "or none — the line the operator triages on")
    proposal_help = (f"{PROPOSAL_HELP}, in a ruling's words (card: … · fix now · "
                     "fold into <slice> · close · do it), one line of at most "
                     f"{asks_checks.PROPOSAL_MAX} characters — the operator reads it "
                     "with the headline and the Consequence; one that opens `card:` "
                     "makes a card request where the table would close the entry; "
                     "required for an action and an improvement, refused on a decision")
    provenance_help = ("witnessed | read, then role, phase, round, and the artifact "
                       "with the full record")
    severity_help = "the grade, where the entry has one"

    p = verb("append", "add one entry with its labels; prints its id")
    p.add_argument("--kind", choices=list(KINDS), type=_label_value,
                   help="what the entry is — it decides which of the labels "
                        "below the entry carries")
    p.add_argument("--section", help=argparse.SUPPRESS)
    p.add_argument("--headline", required=True, help=headline_help)
    p.add_argument("--body", required=True, help=body_help)
    p.add_argument("--consequence", required=True, help=consequence_help)
    p.add_argument("--proposal", help=proposal_help)
    _add_ask_args(p)
    p.add_argument("--provenance", help=provenance_help)
    p.add_argument("--by", help="who appends — role, phase and round")
    p.add_argument("--severity", choices=SEVERITIES, type=_label_value, help=severity_help)
    _add_label_args(p)
    # `--kind` is required unless the suppressed `--section` stands in for
    # it; the usage line an author reads says it is required.
    usage = " ".join(p.format_usage().removeprefix("usage:").split())
    p.usage = "%(prog)s" + re.sub(r"\[(--kind \{[^}]*\})\]", r"\1",
                                  usage.removeprefix(p.prog), count=1)

    verb("list", "ids, headlines and Consequence lines by kind")

    p = verb("note", "add a dated paragraph to one entry", entry=True)
    p.add_argument("--by", required=True, help="who notes — role and round")
    p.add_argument("--text", required=True, help="the note, or - for stdin")
    form = p.add_mutually_exclusive_group()
    form.add_argument("--replaces", metavar="PASSAGE",
                      help="this note takes the place of the entry's one note that holds "
                           "the passage, whose text stays as a history note")
    form.add_argument("--left", action="store_true",
                      help="the wrap-up: you looked at the entry and changed nothing — "
                           "the note says why, and is the entry's mark")
    p.add_argument("--clears", choices=CLEARABLE, type=_label_value,
                   help="the wrap-up, or the run-slice session with the operator's answer: "
                        "the entry holds the push, or the test phase, up no longer, for "
                        "the reason the note gives — a note of its own, without "
                        "--replaces or --left")
    p.add_argument("--unsettled", choices=CLEARABLE, type=_label_value,
                   help="the wrap-up, a code-writer on what a base's commit has already, "
                        "or once the wrap-up is over a phase's own role: the entry holds "
                        "that up, and is not one to fix "
                        "first: a commit of the slice holds what the push must not carry, "
                        "which none after it takes out, or the slice falls short of a "
                        "criterion worded right, which the test phase fails — a note of "
                        "its own, as --clears is")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("strike", "strike one entry, or replace its strike; prints its heading",
             entry=True)
    p.add_argument("--reason", required=True,
                   help="why — resolved/refuted names the commit and the re-run")
    p.add_argument("--by", help="who strikes, e.g. `wrap-up`")
    p.add_argument("--commit", help="the commit that resolved the entry")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("unstrike", "put an entry back whose strike does not hold; prints its heading",
             entry=True)
    p.add_argument("--by", required=True, help="who puts it back — role and round")
    p.add_argument("--reason", required=True,
                   help="what shows that the strike does not hold")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("amend", "correct a live entry: each field given replaces the entry's, "
                      "whose old text stays as a history note; prints its heading",
             entry=True)
    p.add_argument("--amended-by", required=True, help="who corrects it — role and round")
    p.add_argument("--note", required=True,
                   help="why: what was found that the entry said wrong, or - for stdin")
    p.add_argument("--replace", action="append", nargs=2, metavar=("OLD", "NEW"),
                   help="one passage of a field, for a small correction: OLD, which has to "
                        "stand exactly once in the headline, body, consequence, proposal, "
                        "provenance, options and check together, becomes NEW; repeat it "
                        "for each passage")
    p.add_argument("--by", help="who wrote the entry, where that is recorded wrong — "
                                "never who amends it")
    p.add_argument("--headline", help=headline_help)
    p.add_argument("--body", help=body_help)
    p.add_argument("--consequence", help=consequence_help)
    p.add_argument("--proposal", help=proposal_help)
    _add_ask_args(p)
    p.add_argument("--provenance", help=provenance_help)
    p.add_argument("--severity", choices=SEVERITIES, type=_label_value, help=severity_help)
    _add_label_args(p, relabel=True)
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("relabel", "give an entry its labels or correct them", entry=True)
    p.add_argument("--by", required=True, help="who relabels")
    p.add_argument("--note", required=True,
                   help="what was found that the labels now say, or - for stdin")
    p.add_argument("--kind", choices=list(KINDS), type=_label_value,
                   help="the corrected kind; the id stays")
    _add_label_args(p, relabel=True)
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")
    p.add_argument("--dry-run", action="store_true",
                   help="print the note and the route the entry would take, and "
                        "write nothing")

    p = verb("restate", "give an entry the section the document shows for it, in place "
                        "of its author's text, which the record keeps", entry=True)
    p.add_argument("--by", required=True, help="who restates")
    p.add_argument("--headline", required=True,
                   help="the section's heading: the ask, as the operator reads it")
    p.add_argument("--body", required=True,
                   help="the story as it stands, told once — for a card request the "
                        "card's text, for a word request the exact edit and the rule; "
                        "or - for stdin")
    p.add_argument("--consequence", help="the Consequence line, where the story changed it; "
                                         "left out, a previous restatement's stays")
    p.add_argument("--provenance", help="the Provenance line, where you witnessed or read "
                                        "it anew: " + provenance_help + "; left out, a "
                                        "previous restatement's stays")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("propose", "give an entry its proposal, or replace it", entry=True)
    p.add_argument("--by", required=True, help="who proposes")
    p.add_argument("--text", required=True,
                   help="what Agree does, in a ruling's words, one line of at most "
                        f"{asks_checks.PROPOSAL_MAX} characters, or - for stdin")
    mark = p.add_mutually_exclusive_group()
    mark.add_argument("--card", dest="mark", action="store_const", const="card",
                      help="the wrap-up asks for a card, the entry restated as the card; "
                           "it becomes a card request")
    mark.add_argument("--word", dest="mark", action="store_const", const="word",
                      help="the wrap-up asks for the operator's word on an edit a rule of "
                           "the project reserves for them, the entry restated as the exact "
                           "edit and the rule; the entry comes to them")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("fold", "append an entry verbatim to the slice it is for — to its slice.md "
                     "while it is still unplanned, as a bullet to its incoming_rulings.md "
                     "once its preparer seeded its plan.md (its requirements put, or its "
                     "plan loop running before its first phase); refused for one planned "
                     "or running — and stage that file; prints what records it after its "
                     "commit: the rule for an entry that holds a ruling, its commit "
                     "pushed first; the strike otherwise", entry=True)
    p.add_argument("--into", metavar="SLICE",
                   help="the slice to fold it into, by its number (12, 012 or "
                        "012_slug), in place of the one its for label names")
    p.add_argument("--date", help="YYYY-MM-DD, the date the fold's first line "
                                  "carries; today when omitted")

    p = verb("worklist", "what waits for the wrap-up, with what is asked of each, and "
                         "what is owed before the push and before the test phase")
    p.add_argument("--fixes", action="store_true",
                   help="what the fixes pass takes instead: every entry marked fix now "
                        "whose ruling is not carried out, with the ruled change")

    p = verb("fix-now", "mark a ruled entry as one the fixes pass makes — the wrap-up "
                        "makes it, the driver gates, lands and records it", entry=True)
    p.add_argument("--by", required=True, help="who marks it — the continuation")
    p.add_argument("--change",
                   help="the ruled change, the ruling's words quoted, where the proposal "
                        "the ruling agreed to does not say it alone")
    basis = p.add_mutually_exclusive_group()
    basis.add_argument("--standing", metavar="WORDS",
                       help="Pilot's ruling of a request for the operator's word, taken on "
                            "the operator's standing word: the words of Pilot's note that "
                            "cite it, quoted as the note writes them")
    basis.add_argument("--word", metavar="ASK",
                       help="the answer in a later asks document, taken from its block: "
                            f"{WORD_REF}, relative to the slice folder; the entry's ruling "
                            "where it holds none; on a request for the operator's word "
                            "refused unless the block's by is a person's handle")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("show", "one or more entries in full — body, notes, labels, marks, the "
                     "ruling; without an id, every live entry")
    p.add_argument("ids", nargs="*", metavar="<id>", help=id_help)
    p.add_argument("--card", action="store_true",
                   help="the card each named entry files: the section's heading, then "
                        "its body")

    p = verb("render", "write close-out-record.md, and close-out.md — the document "
                       "Pilot reads — unless Pilot wrote it back")
    p.add_argument("--step", help="the plan task the brief names, as the document's "
                                  "`step`; kept for every later render")
    p.add_argument("--summary", help="what the document is about, in one line; kept")
    p.add_argument("--context", action="append", metavar="PARAGRAPH",
                   help="a paragraph the asks share, before the run's own — the slice "
                        "in two lines; repeat it for each; kept")

    p = verb("absorb", "read close-out.md, as Pilot wrote it back, into the store: each "
                       "block's answer lines into its entry's ruling")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("rule", "record what was done on an entry's ruling — strikes the entry; "
                     "a second rule replaces what was done", entry=True)
    p.add_argument("--did", required=True,
                   help="what was done: carded as <card>, fixed in <commit>, folded "
                        "into <slice>, closed")
    p.add_argument("--commit", help="the commit of what was done, on the upstream of the "
                                    "branch checked out in --repo — refused otherwise")
    p.add_argument("--repo", help="the repository the commit is in; the one holding the "
                                  "slice folder when omitted")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = verb("settle", "settle a criterion owed after an operator's action — writes its "
                       "verdict into verification.json and strikes the action that waited "
                       "on it; a criterion settled already is settled again")
    p.add_argument("vid", metavar="<Vid>",
                   help="the criterion's id in verification.json, like V17")
    p.add_argument("--verdict", required=True, choices=SETTLE_VERDICTS,
                   help="what the criterion is, now that the action has happened")
    p.add_argument("--evidence", required=True, action="append",
                   help="the operator's words, or what was observed once the action had "
                        "happened, or - for stdin; repeatable, each added after the "
                        "evidence the criterion holds")
    p.add_argument("--rationale",
                   help="replaces the criterion's whole rationale; when omitted, "
                        "`Settled <verdict> after <owed_after>, <date>.` goes after the "
                        "rationale it holds, replacing it only where it is empty or a "
                        "one-sentence `Needs …` placeholder")
    p.add_argument("--by", help="who settles — signs the strike, and the note on an "
                                "action that still waits on another criterion")

    p = verb("close", "close the report once its answers are carried out: every live "
                      "entry struck, but one whose ruling nobody carried out")
    p.add_argument("--by", help="who closes — the continuation omits it, so the record "
                                "names no signer")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    for p in sub.choices.values():
        _positionals_first(p)
    return parser, sub.choices


def _positionals_first(p: argparse.ArgumentParser) -> None:
    """Set `p`'s usage to argparse's own line with the positionals moved
    from its tail to right after the verb, in their order — `strike
    <close-out.md> <id> --reason REASON …`. A custom usage already set
    (append's required `--kind`) is reordered the same way."""
    usage = " ".join(p.format_usage().removeprefix("usage:").split())
    shapes = {"?": "[{}]", "*": "[{} ...]"}
    tokens = [shapes.get(a.nargs, "{}").format(a.metavar)
              for a in p._actions if not a.option_strings]
    if not tokens:
        return
    tail = " " + " ".join(tokens)
    assert usage.startswith(p.prog) and usage.endswith(tail), usage
    rest = usage.removeprefix(p.prog).removesuffix(tail)
    p.usage = "%(prog)s" + tail + rest


def verb_usage(*verbs: str) -> str:
    """The named verbs as a dispatch carries them: each verb's usage line
    (one line, `-h` dropped) followed by one indented line per argument
    with its help, a positional labelled by its metavar. Rendered from the
    parser, so an agent handed this block has the argument shapes without a
    `--help` round trip and the block cannot say something the CLI does
    not. The positionals lead the line: an agent reads it as the call's
    shape, and argparse's positionals-last order had agents type a
    trailing `slice` literally and put the id before the report."""
    _, subs = build_parser()
    out: list[str] = []
    for verb in verbs:
        sub = subs[verb]
        usage = " ".join(sub.format_usage().removeprefix("usage:").split())
        out.append(usage.replace(" [-h]", ""))
        for action in sub._actions:
            # `slice` is the report path the dispatch line already names
            if action.dest in ("help", "slice") or not action.help \
                    or action.help == argparse.SUPPRESS:
                continue
            name = ", ".join(action.option_strings) or action.metavar or action.dest
            if isinstance(name, tuple):
                name = " ".join(name)
            out.append(f"    {name}: {action.help}")
    return "\n".join(out)


def labels_text() -> str:
    """The contract's `## The labels` section, verbatim, up to the next
    `## ` heading."""
    try:
        text = CONTRACT_DOC.read_text(encoding="utf-8")
    except OSError as e:
        raise ReportError(f"{CONTRACT_DOC} is unreadable: {e}") from None
    lines = text.split("\n")
    try:
        start = lines.index(LABELS_HEADING)
    except ValueError:
        raise ReportError(f"{CONTRACT_DOC} has no `{LABELS_HEADING}` "
                          "section") from None
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[start:end]).rstrip("\n")


def main(argv=None) -> int:
    parser, _ = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "labels":
            print(labels_text())
            return 0
        slice_dir = slice_dir_of(args.slice)
        if not slice_dir.is_dir():
            print(f"Error: slice directory not found: {slice_dir}", file=sys.stderr)
            return 2
        command = args.command
        if command == "init":
            created = init_report(slice_dir)
            print(f"{'created' if created else 'exists'} {store_path(slice_dir)}")
        elif command == "append":
            print(_append_cli(slice_dir, args))
        elif command == "list":
            print(list_view(slice_dir))
        elif command == "note":
            print(_note_cli(slice_dir, args))
        elif command == "strike":
            _check_commit(slice_dir, args.commit)
            print(strike_entry(slice_dir, args.id, args.reason, by=args.by,
                               commit=args.commit, date=args.date))
        elif command == "unstrike":
            print(unstrike_entry(slice_dir, args.id, args.by, args.reason,
                                 date=args.date))
        elif command == "amend":
            print(_amend_cli(slice_dir, args))
        elif command == "relabel":
            print(relabel_entry(slice_dir, args.id, args.by, _stdin_or(args.note),
                                kind=args.kind,
                                labels=normalise_for(_labels_from(args), slice_dir),
                                date=args.date, dry_run=args.dry_run))
        elif command == "restate":
            print(_restate_cli(slice_dir, args))
        elif command == "propose":
            print(_propose_cli(slice_dir, args))
        elif command == "fold":
            print(fold_entry(slice_dir, args.id, into=args.into, date=args.date))
        elif command == "worklist":
            print(fixes_view(slice_dir) if args.fixes else worklist_view(slice_dir))
        elif command == "fix-now":
            print(fix_now_entry(slice_dir, args.id, args.by, change=args.change,
                                date=args.date, standing=args.standing, word=args.word))
        elif command == "show":
            if args.card and not args.ids:
                raise ReportError("show --card names the entries whose card it prints")
            print(card_view(slice_dir, args.ids) if args.card
                  else show_view(slice_dir, args.ids))
        elif command == "render":
            print(render_report(slice_dir, step=args.step, summary=args.summary,
                                context=args.context))
        elif command == "absorb":
            print("\n".join(absorb_report(slice_dir, date=args.date)))
        elif command == "rule":
            print(rule_entry(slice_dir, args.id, args.did, commit=args.commit,
                             date=args.date, repo=args.repo))
        elif command == "settle":
            print("\n".join(settle_criterion(slice_dir, args.vid, args.verdict,
                                             [_stdin_or(e) for e in args.evidence],
                                             rationale=args.rationale, by=args.by)))
        elif command == "close":
            n, stay = close_report(slice_dir, by=args.by, date=args.date)
            if stay:
                print(f"{_plural(n, 'entry', 'entries')} closed; the report stays "
                      f"open over {', '.join(stay)}, ruled and not carried out")
            else:
                print(f"closed, {_plural(n, 'entry', 'entries')} with it")
    except ReportError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
