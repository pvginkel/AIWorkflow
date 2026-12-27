"""A run that owes something before its push or its Acceptance: the entry and what is written on it,
the run up to the driver's hold with the stop and its asks, and a slice over real git. Stdlib only.
"""

import contextlib
import io
import json
import tempfile
from pathlib import Path

import asks
import asks_document
import close_out_edits
import close_out_store
from testkit_git import plain_git, sh
from testkit_loop import ScriptedLoop, V, run_to_exit
from testkit_slice import load_state, make_slice, rc

CODE = [V["exec_done"], V["review_signoff"]]
WRAP_DONE = {"outcome": "done", "summary": "reconciled", "fixed": [],
             "commits": []}
OPTIONS = ["Fix it first", "Go on", "Stop the slice"]
HEADLINE = "Production addresses stand in a public repository's tests"


# -- the report, and what is written on it -------------------------------------

def enter(slice_dir, kind="defect", headline=HEADLINE, body="`src/app.py` "
          "holds two addresses of production.", area="plain", **kw):
    """An entry in the report, made where it is not there yet: its id."""
    close_out_store.init_report(slice_dir)
    kw.setdefault("consequence", "a stranger reads where production is")
    kw.setdefault("provenance", "read — code-writer")
    kw.setdefault("by", "code-writer")
    return close_out_store.append_entry(
        slice_dir, kind, headline, body,
        labels={"trigger": "ordinary-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": area,
                "repo": "repo"}, **kw)


def enters(**kw):
    """A step's effect: the session enters it."""
    return lambda loop: enter(loop.slice_dir, **kw)


def clear(slice_dir, eid, text="On origin since May.", before="push",
          by="wrap-up"):
    close_out_edits.add_note(slice_dir, eid, by, text, clears=before)


def clears(eid, *args, **kw):
    """A step's effect: the session writes a clearing note."""
    return lambda loop: clear(loop.slice_dir, eid, *args, **kw)


def unsettles(eid, text, before="push"):
    """A step's effect: the wrap-up notes that it is not one to fix first."""
    return lambda loop: close_out_edits.add_note(loop.slice_dir, eid, "wrap-up",
                                                 text, unsettled=before)


def entry(slice_dir, eid):
    store = json.loads((slice_dir / "close-out.json").read_text())
    return next(e for e in store["entries"] if e["id"] == eid)


# -- a run, and the stop --------------------------------------------------------

def ran(loop):
    """The run to its end, its announcements kept off the suite's output."""
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(loop)


def scripted(slice_dir, repo, wrap=None, doc=None, tested=False, cls=None,
             verdict=WRAP_DONE, **kw):
    """The run up to its hold, and past it where `tested`: what the wrap-up
    and the doc-writer do is `wrap` and `doc`. A session after the script is
    spent fails the test, so a run that is held has dispatched nothing."""
    return (cls or ScriptedLoop)(
        slice_dir, [*CODE, (*V["doc_done"], *([doc] if doc else [])),
                    *([V["test_clean"]] if tested else [])],
        repo_root=repo, wrap_ups=[(verdict, *([wrap] if wrap else []))], **kw)


def resumed(slice_dir, repo, script):
    return ScriptedLoop(slice_dir, script, repo_root=repo, resume=True)


def stop(loop):
    """The run, stopped by the hold: what it says, `bailout.json`."""
    assert ran(loop) == 4
    bail = json.loads((loop.slice_dir / "bailout.json").read_text())
    assert (bail["reason"], bail["question"], bail["phase"]) == (
        "owed_hold", True, None)
    assert load_state(loop.slice_dir)["run_phase"] == "delivery"
    return bail


def documents(slice_dir):
    return sorted((slice_dir / "asks").glob("*.md"))


def put(loop):
    """The stop's asks by id, as its document's store holds them."""
    bail = stop(loop)
    document = Path(bail["document"])
    store = asks.load(asks.store_of(document))
    assert list(asks_document.read_back(document.read_text())) == [
        ask["id"] for ask in store["entries"]]
    return {ask["id"]: ask for ask in store["entries"]}


def one(loop):
    """The stop's single ask, and the line of the bail's details on it."""
    [ask] = put(loop).values()
    details = json.loads((loop.slice_dir / "bailout.json").read_text())[
        "details"]
    head, _, line = details.partition("\n")
    assert head == ("1 close-out entry is owed before the slice goes out, "
                    "neither fixed nor cleared:")
    assert line.startswith(f"- {ask['id']} — ")
    return ask, line


# -- a real repository ----------------------------------------------------------

@contextlib.contextmanager
def real():
    """A slice over real git: the code repo with src/app.py, which B1 names,
    and src/other.py, which it does not, and the specs."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        (repo / "src").mkdir()
        for name in ("app", "other"):
            (repo / "src" / f"{name}.py").write_text(f"{name} = 1\n")
        specs = slice_dir.parent.parent
        (specs / ".git").rmdir()
        for where in (specs, repo):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init")
        enter(slice_dir, area="sensitive")
        yield slice_dir, repo


def commit(repo, path, text):
    (repo / path).write_text(text)
    sh(repo, "add", path)
    sh(repo, "commit", "-qm", f"touch {path}")


def commits(path, text="x = 2\n"):
    """A step's effect: a commit to the code repo's `path`."""
    return lambda loop: commit(loop.repo_root, path, text)


def also(*steps):
    def effect(loop):
        for step in steps:
            step(loop)
    return effect


def told(wrap=None, doc=None, verdict=WRAP_DONE, plant=True, **kw):
    """A run held on one entry: the ask, and the line of the details."""
    kw = {"due": "push", **kw}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        if plant:
            enter(slice_dir, **kw)
        ask, line = one(scripted(slice_dir, repo, wrap=wrap, doc=doc,
                                 verdict=verdict))
        assert (slice_dir / "close-out-record.md").exists()
        return ask, line


def writes(text, **kw):
    """A step's effect: a plain note on B1, by the wrap-up."""
    return lambda loop: close_out_edits.add_note(loop.slice_dir, "B1", "wrap-up",
                                                 text, **kw)


def notes(text, eid="B1", by="code-writer P2 r1"):
    return lambda loop: close_out_edits.add_note(loop.slice_dir, eid, by, text)
