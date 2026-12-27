#!/usr/bin/env python3
"""The asks a stage puts to the operator or to Pilot — one store, its render, its read-back.

Every ask a program acts on is data (${CLAUDE_PLUGIN_ROOT}/docs/pilot.md § The
documents). The agent that judges writes entries into a store,
`<slice>/asks/<n>-<slug>.json`; this tool renders the store to the document
beside it, `<n>-<slug>.md`, in the grammar of the `document-format` skill,
and the stage registers that document with Pilot. Once Pilot has written the
answers back into the document, `absorb` reads its answer lines into the
store, where the continuation finds each entry's ruling. Nobody writes a
block by hand, and nobody edits either file by hand. Stdlib only; importable
by the loops and by close_out_store.py, and a CLI for the skills and the
sub-agents:

  init     create `asks/<n>-<slug>.json` under a slice folder, numbered after
           every file already there, with its opening's typed fields; prints
           its path.
  append   add one ask; refused, naming each fault, when the entry does not
           carry what its kind does. Prints its id: the kind's letter and the
           next number under it (D, Q, A), unless --id names one.
  amend    replace an ask's fields, or with no id the document's own;
           --clear removes an optional one. The id and the kind never change.
  note     add a paragraph to an ask, with who wrote it and the date.
  list     one line per ask: its id, kind, headline and state.
  show     asks in full, as the document shows them, with any answer lines.
  render   write the document beside the store and print its path; refused
           while the store holds what Pilot would refuse, and over a
           document that already carries answers.
  absorb   read a written-back document's answer lines into its store and
           print each ask's state.

**The store.** `{title, summary?, step?, for?, context: [paragraph],
premises?: [{premise, fact, changes}], out_of_scope?: [line], size?: {phases,
repos: [name], tests?}, entries: [entry]}`, an entry `{id, kind, put_at, headline,
body, options?: [{label, line?}], recommend?, proposal?, default?, check?,
due?, notes?: [{by, date, text}], answer_lines?}`, `put_at` the time `append`
put it (offset-aware ISO, kept through every later change; an ask of an older
store has none). The kind is the block's:
a `decision` carries `options` (with an optional `recommend`) or a
`proposal`, and may carry `check`; a `question` may carry `default`; an
`action` may carry `options` and `check`, and `due` (merge, test, push or
close), which the store keeps for the driver and the document never shows,
since no block takes it. A body, a context
paragraph and a note are Markdown, with no heading and no block in them.
The opening's typed fields are lines: each premise that does not hold, what
it holds, what is true and what that changes; each matter the work leaves
out, ending on its fate; the size, the phases it comes to, the repositories
it touches and the existing tests it changes. A loop's context is its own paragraphs; an
author's is one line, what those fields do not say.

**The document** is asks_document.py's: how a store is rendered, and how the answer
lines are read back. `absorb` puts each ask's in its entry as `answer_lines`; a block with
none drops them, so an Undo reads back as an open ask. A document whose blocks are not
the store's asks, by id and kind, is refused. What else is refused, of a store and of an
author's text, asks_checks.py says.

`<store>` is the store's path or its document's: a `.md` argument resolves
to the `.json` beside it. Every read-modify-write holds an exclusive flock on
the store's folder; a filesystem that refuses it gets the write without it.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from asks_checks import (
    _ARTICLE,
    AGENT,
    BLOCK_KEYS,
    CLAIM,
    DEFERRED,
    DUES,
    KINDS,
    OPENING_FIELDS,
    OPENING_MAX,
    PREMISE_PARTS,
    PROPOSAL_MAX,
    AskError,
    _cli_citations,
    _frame_problems,
    _refuse,
    entry_problems,
    opening_problems,
    proposal_problems,
)
from asks_document import read_back, render, section

LETTERS = {"decision": "D", "question": "Q", "action": "A"}

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_NUMBERED = re.compile(r"(\d+)-")


def _now_iso() -> str:
    """The time an ask is put (`put_at`): the process's local wall clock,
    offset-aware, as the loops write every time (`loop_basics._now_iso`)."""
    return dt.datetime.now().astimezone().isoformat()


# ---------------------------------------------------------------- paths

def store_of(path: Path | str) -> Path:
    """The store a path names: a `.json` itself, a `.md` the store beside it."""
    p = Path(path)
    if p.suffix == ".json":
        return p
    if p.suffix == ".md":
        return p.with_suffix(".json")
    raise AskError(f"{p} is neither a store (.json) nor its document (.md)")


def document_of(path: Path | str) -> Path:
    return store_of(path).with_suffix(".md")


def next_path(slice_dir: Path | str, slug: str) -> Path:
    """`<slice>/asks/<n>-<slug>.json`, `n` one past every numbered file in
    `asks/`, so the documents are numbered in the order written over the
    slice's life."""
    if not SLUG.fullmatch(slug):
        raise AskError(f"the slug `{slug}` is not lower-case words joined by hyphens")
    folder = Path(slice_dir) / "asks"
    taken = [int(m[1]) for f in (folder.iterdir() if folder.is_dir() else ())
             if (m := _NUMBERED.match(f.name))]
    return folder / f"{max(taken, default=0) + 1}-{slug}.json"


# ---------------------------------------------------------------- store I/O

@contextlib.contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """An exclusive flock on the stores' folder for one read-modify-write; a
    filesystem that cannot lock gets the write without it."""
    fd = None
    try:
        fd = os.open(folder, os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        if fd is not None:
            os.close(fd)
            fd = None
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)


def _write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def load(path: Path | str) -> dict:
    path = store_of(path)
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise AskError(f"{path} does not exist — `asks.py init` creates it") from None
    except (OSError, json.JSONDecodeError) as e:
        raise AskError(f"{path} cannot be read: {e}") from None
    if not isinstance(store, dict) or not isinstance(store.get("entries"), list):
        raise AskError(f"{path} is not an asks store")
    return store


def save(path: Path | str, store: dict) -> None:
    _write_atomic(store_of(path),
                  json.dumps(store, indent=2, ensure_ascii=False) + "\n")


@contextlib.contextmanager
def editing(path: Path | str) -> Iterator[dict]:
    """The store, locked for one read-modify-write; saved when the block
    ends without an exception."""
    path = store_of(path)
    with _locked(path.parent):
        store = load(path)
        yield store
        save(path, store)


def render_file(path: Path | str) -> Path:
    """Write the document beside the store. A document already there that
    carries answers is Pilot's write-back and is never rendered over."""
    spath = store_of(path)
    doc = document_of(spath)
    with _locked(spath.parent):
        text = render(load(spath))
        if doc.exists():
            try:
                old = read_back(doc.read_text(encoding="utf-8"))
            except AskError as e:
                raise AskError(f"{doc} is there and cannot be read ({e}); move it aside "
                               "if no one has answered it") from None
            answered = [bid for bid, block in old.items() if block["lines"]]
            if answered:
                raise AskError(f"{doc} carries answers ({', '.join(answered)}): Pilot "
                               "wrote it back, so it is never rendered over. Absorb it; "
                               "a revised ask goes into a new document (`init`)")
        _write_atomic(doc, text)
    return doc


def state(entry: dict) -> str:
    """Where an ask stands, from its answer lines: open, answered, deferred,
    claimed or done, and by whom; no `by` is Pilot's, as `by: agent` is."""
    lines = entry.get("answer_lines") or {}
    by = lines.get("by", AGENT)
    if "done" in lines:
        return f"done by {by}"
    answer = lines.get("answer")
    if answer is None:
        return "open"
    if answer == DEFERRED:
        return f"deferred to {lines.get('to')} by {by}"
    if answer == CLAIM and by == AGENT:
        return "claimed by Pilot, not done"
    return f"answered by {by}: {answer}"


def absorb(store: dict, text: str) -> list[str]:
    """Read a written-back document's answer lines into its store: each
    ask's `answer_lines`, dropped from an ask whose block has none. Returns a
    line per ask, its id and state."""
    read = read_back(text)
    entries = store["entries"]
    ids = [e["id"] for e in entries]
    found = [f"ask {i} has no block in the document" for i in ids if i not in read]
    found += [f"block {b} is no ask of the store" for b in read if b not in ids]
    found += [f"ask {e['id']} is {_ARTICLE[e['kind']]} {e['kind']} in the store and "
              f"{_ARTICLE[read[e['id']]['kind']]} {read[e['id']]['kind']} in the document"
              for e in entries if e["id"] in read and read[e["id"]]["kind"] != e["kind"]]
    _refuse("the document is not this store's", found)
    for entry in entries:
        lines = read[entry["id"]]["lines"]
        if lines:
            entry["answer_lines"] = lines
        else:
            entry.pop("answer_lines", None)
    return [f"{e['id']}  {state(e)}" for e in entries]


def absorb_file(path: Path | str) -> list[str]:
    doc = document_of(path)
    try:
        text = doc.read_text(encoding="utf-8")
    except OSError as e:
        raise AskError(f"{doc} cannot be read: {e}") from None
    with editing(doc) as store:
        return absorb(store, text)


# ---------------------------------------------------------------- writes

def new_store(title: str, *, summary: str | None = None, step: str | None = None,
              for_: str | None = None, context: list[str] | tuple = (),
              premises: list[dict] | None = None, out_of_scope: list[str] | None = None,
              size: dict | None = None) -> dict:
    store: dict = {"title": title.strip()}
    for key, value in (("summary", summary), ("step", step), ("for", for_)):
        if value is not None and value.strip():
            store[key] = value.strip()
    store["context"] = list(context)
    for key, value in (("premises", premises), ("out_of_scope", out_of_scope),
                       ("size", size)):
        _set_opening(store, key, value)
    store["entries"] = []
    _refuse("the store cannot be created", _frame_problems(store))
    return store


def create(slice_dir: Path | str, slug: str, title: str, **frame) -> Path:
    """A new store, `asks/<n>-<slug>.json` under the slice folder; its path."""
    store = new_store(title, **frame)
    folder = Path(slice_dir) / "asks"
    folder.mkdir(parents=True, exist_ok=True)
    with _locked(folder):
        path = next_path(slice_dir, slug)
        save(path, store)
    return path


def _options(options) -> list[dict] | None:
    """Options as the store keeps them, from labels, (label, line) pairs or
    {label, line} mappings; an empty line is none."""
    if options is None:
        return None
    out = []
    for opt in options:
        if isinstance(opt, str):
            label, line = opt, None
        elif isinstance(opt, dict):
            label, line = opt.get("label"), opt.get("line")
        else:
            label, line = (list(opt) + [None])[:2]
        item = {"label": label.strip() if isinstance(label, str) else label}
        if isinstance(line, str) and line.strip():
            item["line"] = line.strip()
        out.append(item)
    return out


def next_id(store: dict, kind: str) -> str:
    letter = LETTERS[kind]
    taken = [int(m[1]) for e in store["entries"]
             if (m := re.fullmatch(rf"{letter}(\d+)", e.get("id", "")))]
    return f"{letter}{max(taken, default=0) + 1}"


def _set(entry: dict, key: str, value) -> None:
    """A field given: an empty one removes it, any other replaces it."""
    if value is None:
        return
    if value in ("", []):
        entry.pop(key, None)
    elif key == "options":
        entry[key] = _options(value)
    elif key in ("headline", "recommend", "due"):
        entry[key] = value.strip() if isinstance(value, str) else value
    else:
        entry[key] = value


def append(store: dict, kind: str, headline: str, body: str, *, id: str | None = None,
           **fields) -> str:
    """Add one ask; its id. Refused, naming every fault, when the ask does not
    carry what its kind does. `fields` are the block's keys and `due`."""
    if kind not in KINDS:
        raise AskError(f"the kind `{kind}` is not decision, question or action")
    unknown = set(fields) - set(BLOCK_KEYS) - {"due"}
    if unknown:
        raise AskError(f"no field {', '.join(sorted(unknown))}")
    eid = id or next_id(store, kind)
    if any(e.get("id") == eid for e in store["entries"]):
        raise AskError(f"the store holds an ask {eid} already")
    entry: dict = {"id": eid, "kind": kind, "put_at": _now_iso()}
    _set(entry, "headline", headline)
    _set(entry, "body", body)
    for key in (*BLOCK_KEYS, "due"):
        _set(entry, key, fields.get(key))
    _refuse(f"ask {eid} is refused", entry_problems(entry))
    store["entries"].append(entry)
    return eid


def _find(store: dict, eid: str) -> dict:
    for entry in store["entries"]:
        if entry.get("id") == eid:
            return entry
    raise AskError(f"the store holds no ask {eid}")


def amend(store: dict, eid: str, **fields) -> None:
    """Replace the fields given of one ask; an empty value removes an
    optional one. The id and the kind never change."""
    unknown = set(fields) - {"headline", "body", *BLOCK_KEYS, "due"}
    if unknown:
        raise AskError(f"amend changes no {', '.join(sorted(unknown))}")
    entry = _find(store, eid)
    changed = json.loads(json.dumps(entry))
    for key, value in fields.items():
        _set(changed, key, value)
    _refuse(f"ask {eid} cannot be amended so", entry_problems(changed))
    entry.clear()
    entry.update(changed)


def _set_opening(store: dict, key: str, value) -> None:
    """A typed field of the opening given: an empty one removes it. A size
    given in part keeps the rest of the one there, its repositories replaced
    whole where given."""
    if value is None:
        return

    def strip(v):
        return v.strip() if isinstance(v, str) else v

    if key == "premises" and isinstance(value, list):
        value = [{k: strip(v) for k, v in p.items()} if isinstance(p, dict) else p
                 for p in value]
    elif key == "out_of_scope" and isinstance(value, list):
        value = [strip(v) for v in value]
    elif key == "size" and isinstance(value, dict) and value:
        value = {**(store.get("size") or {}),
                 **{k: v for k, v in value.items() if v is not None}}
        if isinstance(value.get("repos"), list):
            value["repos"] = [strip(r) for r in value["repos"]]
        if isinstance(value.get("tests"), str):
            value["tests"] = value["tests"].strip()
            if not value["tests"]:
                del value["tests"]
    if value in ([], {}):
        store.pop(key, None)
    else:
        store[key] = value


def amend_frame(store: dict, **fields) -> None:
    """Replace the document's own fields given: `title`, `summary`, `step`,
    `for_`, `context`, and the opening's `premises`, `out_of_scope` and
    `size` (in part: its fields given replace the size's); an empty value
    removes an optional one."""
    unknown = (set(fields) - {"title", "summary", "step", "for_", "context"}
               - set(OPENING_FIELDS))
    if unknown:
        raise AskError(f"amend changes no {', '.join(sorted(unknown))}")
    changed = json.loads(json.dumps(store))
    for key, value in fields.items():
        key = "for" if key == "for_" else key
        if value is None:
            continue
        if key in OPENING_FIELDS:
            _set_opening(changed, key, value)
        elif key == "context":
            changed["context"] = list(value)
        elif value.strip():
            changed[key] = value.strip()
        else:
            changed.pop(key, None)
    _refuse("the document cannot be amended so", _frame_problems(changed))
    store.clear()
    store.update(changed)


def note(store: dict, eid: str, by: str, text: str, date: str | None = None) -> None:
    """Add a paragraph to one ask, shown under its body with who wrote it."""
    entry = _find(store, eid)
    changed = json.loads(json.dumps(entry))
    changed.setdefault("notes", []).append(
        {"by": by.strip(), "date": date or dt.date.today().isoformat(), "text": text})
    _refuse(f"ask {eid} cannot take the note", entry_problems(changed))
    entry.clear()
    entry.update(changed)


# ---------------------------------------------------------------- views

def list_view(store: dict) -> str:
    return "\n".join(f"{e['id']}  {e['kind']}  {e['headline']}  [{state(e)}]"
                     for e in store["entries"])


def show_view(store: dict, ids: list[str] | None = None) -> str:
    entries = [_find(store, i) for i in ids] if ids else store["entries"]
    out = []
    for entry in entries:
        due = f", due before the {entry['due']}" if "due" in entry else ""
        out += [f"{entry['id']} — {entry['kind']}, {state(entry)}{due}",
                *section(entry, answers=True)]
    return "\n".join(out).rstrip("\n")


# ---------------------------------------------------------------- CLI

def _frame_args(p: argparse.ArgumentParser, *, title_required: bool) -> None:
    p.add_argument("--title", required=title_required,
                   help="the document's title, one line")
    p.add_argument("--summary", help="what a document of more than one ask is about, "
                                     "one line, no counts")
    p.add_argument("--step", help="the plan task the brief names, as `step`")
    p.add_argument("--for", dest="for_", metavar="HANDLE",
                   help="the handle of the person who should answer")
    p.add_argument("--context", action="append", metavar="LINE",
                   help="the one line the asks share that the opening's fields do not "
                        f"say, at most {OPENING_MAX} characters; - for stdin")
    p.add_argument("--premise", action="append", nargs=3,
                   metavar=("PREMISE", "FACT", "CHANGES"),
                   help="a premise of the slice that does not hold: what it holds, what "
                        "is true, what that changes — a sentence each, no evidence; "
                        "repeat it for each")
    p.add_argument("--out-of-scope", dest="out_of_scope", action="append", metavar="LINE",
                   help="a matter the work found and leaves out, a line ending on its fate: "
                        "closed and why, or the slice that holds it; repeat it for each")
    p.add_argument("--phases", type=int, metavar="N",
                   help="the size: the phases the work comes to")
    p.add_argument("--repo", action="append", metavar="NAME",
                   help="the size: a repository the work touches; repeat it for each")
    p.add_argument("--tests", metavar="SENTENCE",
                   help="the size: the existing tests the work changes, a sentence")


def _ask_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--option", action="append", nargs="+", metavar=("LABEL", "LINE"),
                   help="an option: its label, and one line of text if it has one, a "
                        "sentence starting with a capital, which Pilot shows under "
                        "the label; repeat it for each")
    p.add_argument("--recommend", help="the label of the option recommended")
    p.add_argument("--proposal", help="what is proposed, in place of options: one line of "
                                      f"at most {PROPOSAL_MAX} characters; - for stdin")
    p.add_argument("--default", help="a question's suggested answer")
    p.add_argument("--check", help="what tells that the ask is met; read and kept, "
                                   "never acted on by Pilot")
    p.add_argument("--due", help=f"an action's deadline: {', '.join(DUES)}; kept in the "
                                 "store, never rendered")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="asks.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    store_help = "the store, asks/<n>-<slug>.json, or the document beside it"

    p = sub.add_parser("init", help="create a store under a slice folder; prints its path")
    p.add_argument("slice", metavar="<slice-dir>", help="the slice's folder")
    p.add_argument("slug", metavar="<slug>",
                   help="lower-case words joined by hyphens, e.g. requirements")
    _frame_args(p, title_required=True)

    p = sub.add_parser("append", help="add one ask; prints its id")
    p.add_argument("store", metavar="<store>", help=store_help)
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--headline", required=True, help="the ask in one line, its heading")
    p.add_argument("--body", required=True, help="Markdown, or - for stdin")
    p.add_argument("--id", help="the ask's id; the kind's letter and the next number "
                                "when omitted")
    _ask_args(p)

    p = sub.add_parser("amend", help="replace an ask's fields, or with no id the "
                                     "document's; an empty value removes one")
    p.add_argument("store", metavar="<store>", help=store_help)
    p.add_argument("id", metavar="<id>", nargs="?", help="the ask's id, like D1")
    p.add_argument("--headline")
    p.add_argument("--body", help="Markdown, or - for stdin")
    _ask_args(p)
    _frame_args(p, title_required=False)
    p.add_argument("--clear", action="append", choices=(*_CLEAR_ASK, *_CLEAR_FRAME),
                   metavar="FIELD", help="remove an optional field: of the ask, "
                   f"{', '.join(_CLEAR_ASK)}; of the document, {', '.join(_CLEAR_FRAME)}")

    p = sub.add_parser("note", help="add a paragraph to one ask")
    p.add_argument("store", metavar="<store>", help=store_help)
    p.add_argument("id", metavar="<id>", help="the ask's id, like D1")
    p.add_argument("--by", required=True, help="who writes the note")
    p.add_argument("--text", required=True, help="the paragraph, or - for stdin")
    p.add_argument("--date", help="YYYY-MM-DD; today when omitted")

    p = sub.add_parser("list", help="one line per ask")
    p.add_argument("store", metavar="<store>", help=store_help)

    p = sub.add_parser("show", help="asks in full, with their answer lines")
    p.add_argument("store", metavar="<store>", help=store_help)
    p.add_argument("ids", metavar="<id>", nargs="*", help="the asks; all when omitted")

    p = sub.add_parser("render", help="write the document beside the store")
    p.add_argument("store", metavar="<store>", help=store_help)

    p = sub.add_parser("absorb", help="read a written-back document's answer lines "
                                      "into its store")
    p.add_argument("document", metavar="<document>",
                   help="the document Pilot wrote back, asks/<n>-<slug>.md")
    return parser


def _stdin(args: argparse.Namespace, *names: str) -> None:
    """Replace the one argument given as `-` with stdin."""
    taken = False
    for name in names:
        value = getattr(args, name, None)
        values = value if isinstance(value, list) else [value]
        if "-" not in values:
            continue
        if taken or values.count("-") > 1:
            raise AskError("only one argument reads stdin")
        taken = True
        text = sys.stdin.read()
        setattr(args, name, [text if v == "-" else v for v in values]
                if isinstance(value, list) else text)


_CLEAR_ASK = ("options", "recommend", "proposal", "default", "check", "due")
_CLEAR_FRAME = ("summary", "step", "for", "context", "premises", "out-of-scope", "size")


def _ask_fields(args: argparse.Namespace) -> dict:
    if args.option is not None and any(len(o) > 2 for o in args.option):
        raise AskError("an --option is a label and at most one line of text")
    if args.due not in (None, "") and args.due not in DUES:
        raise AskError(f"--due is one of {', '.join(DUES)}")
    return {"options": args.option, "recommend": args.recommend, "proposal": args.proposal,
            "default": args.default, "check": args.check, "due": args.due}


def _frame_fields(args: argparse.Namespace) -> dict:
    premises = None if args.premise is None else [
        dict(zip(PREMISE_PARTS, parts, strict=True)) for parts in args.premise]
    size = None
    if (args.phases, args.repo, args.tests) != (None, None, None):
        size = {"phases": args.phases, "repos": args.repo, "tests": args.tests}
    return {"title": args.title, "summary": args.summary, "step": args.step,
            "for_": args.for_, "context": args.context, "premises": premises,
            "out_of_scope": args.out_of_scope, "size": size}


def _ask_texts(args: argparse.Namespace) -> dict:
    return {"the headline": args.headline, "the body": args.body,
            "`--proposal`": args.proposal, "`--default`": args.default,
            "an `--option`": args.option}


def _frame_texts(args: argparse.Namespace) -> dict:
    return {"the title": args.title, "the summary": args.summary,
            "the context": args.context, "a `--premise`": args.premise,
            "an `--out-of-scope`": args.out_of_scope, "`--tests`": args.tests}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        _stdin(args, "body", "proposal", "text", "context")
        command = args.command
        texts = {"init": _frame_texts, "append": _ask_texts, "note": lambda a: {
            "the note": a.text}, "amend": lambda a: {**_ask_texts(a), **_frame_texts(a)}}
        if command in texts:
            _refuse(f"{command} is refused", _cli_citations(texts[command](args)))
        if command in ("append", "amend"):
            _refuse(f"{command} is refused", proposal_problems(args.proposal, "`--proposal`"))
        if command in ("init", "amend"):
            _refuse(f"{command} is refused", opening_problems(
                args.context, args.premise, args.out_of_scope, args.tests))
        if command == "init":
            frame = _frame_fields(args)
            title = frame.pop("title")
            frame["context"] = frame["context"] or []
            print(create(args.slice, args.slug, title, **frame))
        elif command == "append":
            with editing(args.store) as store:
                print(append(store, args.kind, args.headline, args.body, id=args.id,
                             **_ask_fields(args)))
        elif command == "amend":
            ask = {k: v for k, v in _ask_fields(args).items() if v is not None}
            ask.update({k: v for k, v in (("headline", args.headline),
                                          ("body", args.body)) if v is not None})
            frame = {k: v for k, v in _frame_fields(args).items() if v is not None}
            for field in args.clear or ():
                if field in _CLEAR_ASK:
                    ask[field] = ""
                elif field in ("context", "premises", "out-of-scope"):
                    frame[field.replace("-", "_")] = []
                elif field == "size":
                    frame["size"] = {}
                else:
                    frame["for_" if field == "for" else field] = ""
            with editing(args.store) as store:
                if args.id is None:
                    if ask:
                        raise AskError("an ask's fields are amended with its id")
                    amend_frame(store, **frame)
                    print("the document amended")
                else:
                    if frame:
                        raise AskError("the document's fields are amended with no id")
                    amend(store, args.id, **ask)
                    print(f"{args.id} amended")
        elif command == "note":
            with editing(args.store) as store:
                note(store, args.id, args.by, args.text, args.date)
            print(f"{args.id} noted")
        elif command == "list":
            print(list_view(load(args.store)))
        elif command == "show":
            print(show_view(load(args.store), args.ids))
        elif command == "render":
            print(render_file(args.store))
        elif command == "absorb":
            print("\n".join(absorb_file(args.document)))
    except AskError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
