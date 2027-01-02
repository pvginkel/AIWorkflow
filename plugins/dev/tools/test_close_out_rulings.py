"""Tests for close_out_rulings — the answers read back, what is done on each recorded, and the
report closed. `settle` has a suite of its own, test_close_out_rulings_settle.py.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_rulings.py` or via pytest.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import plugin_install  # noqa: E402
import run_records  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    _answered,
    _bare,
    _every_place,
    _files,
    entry_of,
    git,
    make_slice,
    report,
    run_cli,
    store,
    with_flags,
)

# -- absorb -------------------------------------------------------------------

def _commit(cwd, name, push=False):
    """Commit a new file `name` in `cwd`, pushed when asked; returns its hash."""
    (Path(cwd) / name).write_text(f"{name}\n")
    git(cwd, "add", "--", name)
    git(cwd, "commit", "-q", "--no-verify", "-m", name)
    if push:
        git(cwd, "push", "-q")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def _tracking(path, remote=None):
    """`path` made a repository on main, a first commit in it — pushed, and
    main tracking `remote`'s, when a remote is given. Only the files
    `_commit` names are committed, so a slice folder inside stays untracked
    and never stands in a rebase's way."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    _commit(path, "seed.txt")
    if remote is not None:
        git(path, "remote", "add", "origin", str(remote))
        git(path, "push", "-q", "-u", "origin", "main")
    return path


def test_absorb_reads_the_answers_back_into_rulings_the_continuation_carries_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        close_out_document.render_report(slice_dir)
        _answered(slice_dir,
                  A1="done: 2026-10-30T12:00:00Z\nby: pvginkel\nnote: created by hand\n",
                  D1="answer: Change it\nby: pvginkel\nat: 2026-10-30T12:00:00Z\n"
                     "via: app\n",
                  B1="answer: Agree\nby: agent\nnote: |\n  small, and the design is "
                     "known\n",
                  B4="answer: deferred\nto: T9\nat: 2026-10-30T12:00:00Z\n",
                  B2="answer: \"card it: in HelmCharts\"\nby: pvginkel\n")
        code, out, err = run_cli("absorb", slice_dir, "--date", "2026-10-30")
        assert code == 0, err
        assert out.splitlines() == [
            "A1  done by pvginkel", "D1  answered by pvginkel: Change it",
            "B1  answered by agent: Agree", "B3  open", "B4  deferred to T9 by agent",
            "B5  open", "B2  answered by pvginkel: card it: in HelmCharts", "B6  open",
            "B7  open"]
        d1 = entry_of(slice_dir, "D1")
        assert d1["ruling"] == {"answer_lines": {"answer": "Change it", "by": "pvginkel",
                                                 "at": "2026-10-30T12:00:00Z",
                                                 "via": "app"},
                                "did": None, "date": "2026-10-30"}
        assert d1["strike"] is None
        # done and deferred close themselves; Pilot's own choice is said as Pilot's
        a1 = entry_of(slice_dir, "A1")
        assert a1["ruling"]["did"] == "created by hand"
        assert a1["strike"]["reason"] == "done by pvginkel: created by hand"
        b4 = entry_of(slice_dir, "B4")
        assert b4["strike"] == {"reason": "deferred to T9 by Pilot", "by": "Pilot",
                                "date": "2026-10-30", "commit": None}
        # an entry ruled on waits for no wrap-up, and close keeps one not carried out
        assert "B2" not in [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)]
        code, out, _ = run_cli("close", slice_dir, "--by", "run-slice")
        assert out.strip() == ("6 entries closed; the report stays open over D1, B1, B2, "
                               "ruled and not carried out")
        assert store(slice_dir)["closed"] is None
        # the continuation records what it did, which strikes the entry
        code, out, err = run_cli("rule", slice_dir, "B1", "--did", "carded as P-130")
        assert code == 0, err
        assert out.strip() == ("B1: answer: Agree · note: small, and the design is known · "
                               "chosen by Pilot; the operator did not decide this — carded "
                               "as P-130")
        assert entry_of(slice_dir, "B1")["strike"]["by"] == "Pilot's ruling"
        # a commit recorded is one the spec repo's upstream holds
        _tracking(slice_dir.parent.parent, _bare(tmp))
        pushed = _commit(slice_dir.parent.parent, "the-fix.txt", push=True)
        close_out_rulings.rule_entry(slice_dir, "D1", "kept the design open", commit=pushed)
        close_out_rulings.rule_entry(slice_dir, "B2", "carded as KC-12")
        assert entry_of(slice_dir, "D1")["strike"] == {
            "reason": "kept the design open", "by": "the operator's ruling",
            "date": close_out_store._today(), "commit": pushed}
        # a second rule replaces what was done, and the strike the rule wrote with it
        today = close_out_store._today()
        code, out, err = run_cli("rule", slice_dir, "B1", "--did", "carded as P-131")
        assert code == 0, err
        assert out.strip().endswith("chosen by Pilot; the operator did not decide this — "
                                    "carded as P-131")
        b1 = entry_of(slice_dir, "B1")
        assert b1["ruling"]["did"] == "carded as P-131"
        assert b1["strike"] == {"reason": "carded as P-131", "by": "Pilot's ruling",
                                "date": today, "commit": None}
        assert b1["notes"][-1] == {"by": "Pilot's ruling", "date": today,
                                   "text": ["what was done replaced — was: carded as P-130"],
                                   "history": "ruling"}
        # the read-back's strike takes the new words after its `done by <who>:`
        close_out_rulings.rule_entry(slice_dir, "A1", "created by hand, then renamed")
        a1 = entry_of(slice_dir, "A1")
        assert a1["strike"]["reason"] == "done by pvginkel: created by hand, then renamed"
        assert a1["notes"][-1]["text"] == ["what was done replaced — was: created by hand"]
        assert a1["notes"][-1]["by"] == "the operator's ruling"
        for eid, did, needle in (("B6", "x", "B6 holds no ruling to act on"),
                                 ("B1", " carded as  P-131", "rule changes nothing on B1: "
                                  "it records that done already — carded as P-131"),
                                 ("B1", " ", "--did is empty")):
            before = _files(slice_dir)
            code, _, err = run_cli("rule", slice_dir, eid, "--did", did)
            assert code == 2 and needle in err, err
            assert _files(slice_dir) == before
        n, stay = close_out_rulings.close_report(slice_dir, by="run-slice", date="2026-10-30")
        assert (n, stay) == (0, [])
        assert store(slice_dir)["closed"] == {"date": "2026-10-30", "by": "run-slice"}
        # the final render writes the record under the answered asks, verbatim
        close_out_document.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "\n\nClosed: 2026-10-30 — by run-slice\n\n## Ruled\n" in record
        ruled = record[record.index("## Ruled"):record.index("## Record")]
        assert re.findall(r"^### ~~(\w+)", ruled, re.M) == ["A1", "B1", "B2", "B4", "D1"]
        assert ("**Ruling:** answer: Change it · by pvginkel via app · at "
                "2026-10-30T12:00:00Z — kept the design open") in ruled
        assert "**Ruling:** answer: deferred · to: T9 · chosen by Pilot" in ruled
        assert "## Asked" not in record


def test_absorb_refuses_a_document_not_the_stores_and_an_undo_reopens_the_ask():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)
        code, _, err = run_cli("absorb", slice_dir)
        assert code == 2 and "close-out.md cannot be read" in err
        close_out_document.render_report(slice_dir)
        text = report(slice_dir)
        (slice_dir / "close-out.md").write_text(text.replace("id=A1", "id=A9"))
        before = _files(slice_dir)
        code, _, err = run_cli("absorb", slice_dir)
        assert code == 2 and "block A9, which no entry of the store is" in err, err
        assert _files(slice_dir) == before
        (slice_dir / "close-out.md").write_text(text.replace("```action", "```Action"))
        code, _, err = run_cli("absorb", slice_dir)
        assert code == 2 and "is a fault to Pilot" in err, err
        # an answer, then its Undo: the ruling nobody carried out goes again
        (slice_dir / "close-out.md").write_text(
            text.replace("```action id=A1\n", "```action id=A1\nanswer: later\nby: op\n"))
        assert close_out_rulings.absorb_report(slice_dir) == ["A1  answered by op: later"]
        (slice_dir / "close-out.md").write_text(text)
        assert close_out_rulings.absorb_report(slice_dir) == ["A1  open"]
        assert entry_of(slice_dir, "A1")["ruling"] is None


# -- rule --commit: a commit the upstream holds ------------------------------------

def _ruled_slice(tmp, n):
    """A slice whose actions A1..An are each answered `later` by the
    operator and read back: rulings the continuation records what it did
    on."""
    slice_dir = make_slice(tmp)
    close_out_store.init_report(slice_dir)
    for i in range(1, n + 1):
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(ACTION, headline=f"controller: action {i}"))
        assert code == 0, err
    close_out_document.render_report(slice_dir)
    _answered(slice_dir, **{f"A{i}": "answer: later\nby: op\n" for i in range(1, n + 1)})
    assert close_out_rulings.absorb_report(slice_dir) == [
        f"A{i}  answered by op: later" for i in range(1, n + 1)]
    return slice_dir


def _rule(slice_dir, eid, commit, repo=None):
    return run_cli("rule", slice_dir, eid, "--did", f"fixed in {commit}", "--commit", commit,
                   *(("--repo", repo) if repo is not None else ()))


def _rule_refused(slice_dir, eid, commit, *needles, repo=None):
    before = _files(slice_dir)
    code, out, err = _rule(slice_dir, eid, commit, repo=repo)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    assert _files(slice_dir) == before
    return err


def test_rule_refuses_a_commit_not_pushed_and_records_it_once_it_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 2)
        spec = _tracking(slice_dir.parent.parent, _bare(tmp))
        fix = _commit(spec, "fix.txt")
        err = _rule_refused(slice_dir, "A1", fix, f"{fix} is not on origin/main in",
                            "push it first", "git pull --rebase, then git push",
                            "record the hash it has there")
        assert str(slice_dir) in err, err
        # an entry struck already gets its commit on the same terms
        close_out_edits.strike_entry(slice_dir, "A2", "fixed", by="wrap-up")
        _rule_refused(slice_dir, "A2", fix, "is not on origin/main")
        git(spec, "push", "-q")
        code, out, err = _rule(slice_dir, "A1", fix)
        assert code == 0, err
        assert out.strip().endswith(f"fixed in {fix}"), out
        assert entry_of(slice_dir, "A1")["strike"]["commit"] == fix
        # the hash is kept as given, not expanded
        code, _, err = _rule(slice_dir, "A2", fix[:10])
        assert code == 0, err
        assert entry_of(slice_dir, "A2")["strike"] == {
            "reason": "fixed", "by": "wrap-up", "date": close_out_store._today(),
            "commit": fix[:10]}


def test_rule_refuses_the_hash_a_rebase_rewrote_and_records_the_one_it_made():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 1)
        remote = _bare(tmp)
        spec = _tracking(slice_dir.parent.parent, remote)
        before_rebase = _commit(spec, "fix.txt")
        other = Path(tmp) / "other"
        git(tmp, "clone", "-q", str(remote), str(other))
        _commit(other, "theirs.txt", push=True)
        git(spec, "pull", "-q", "--rebase")
        git(spec, "push", "-q")
        rebased = subprocess.run(["git", "rev-parse", "HEAD"], cwd=spec, check=True,
                                 capture_output=True, text=True).stdout.strip()
        assert rebased != before_rebase
        _rule_refused(slice_dir, "A1", before_rebase, f"{before_rebase} is not on origin/main",
                      "git pull --rebase")
        code, _, err = _rule(slice_dir, "A1", rebased)
        assert code == 0, err
        assert entry_of(slice_dir, "A1")["strike"]["commit"] == rebased


def test_rule_refuses_a_branch_without_an_upstream_and_a_hash_that_is_no_commit():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 1)
        spec = _tracking(slice_dir.parent.parent)
        head = _commit(spec, "fix.txt")
        _rule_refused(slice_dir, "A1", head,
                      f"{head} is not on an upstream: main in {slice_dir} has none")
        git(spec, "checkout", "-q", "--detach")
        _rule_refused(slice_dir, "A1", head, "is not on an upstream: HEAD in")
        unknown = "0123456789abcdef0123456789abcdef01234567"
        _rule_refused(slice_dir, "A1", unknown, f"{unknown} is no commit in {slice_dir}")
        try:     # what git would read as an option is no commit either
            close_out_rulings.rule_entry(slice_dir, "A1", "fixed", commit="--all")
            raise AssertionError("an option for a commit must raise")
        except ReportError as e:
            assert "--all is no commit in" in str(e), e
        assert entry_of(slice_dir, "A1")["strike"] is None
        # the store's own refusals come first, and still hold
        _rule_refused(slice_dir, "A9", unknown, "no entry A9 in the report")


def test_rule_repo_names_the_repository_the_commit_is_in():
    """The code-repo case: the slice folder sits in the spec repo, the fix
    landed in another one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 3)
        spec = _tracking(slice_dir.parent.parent, _bare(tmp, "specs.git"))
        code_repo = _tracking(Path(tmp) / "code", _bare(tmp, "code.git"))
        in_code = _commit(code_repo, "fix.txt", push=True)
        in_spec = _commit(spec, "doc.txt", push=True)
        _rule_refused(slice_dir, "A1", in_code, f"{in_code} is no commit in {slice_dir}")
        code, _, err = _rule(slice_dir, "A1", in_code, repo=code_repo)
        assert code == 0, err
        assert entry_of(slice_dir, "A1")["strike"]["commit"] == in_code
        _rule_refused(slice_dir, "A2", in_spec, f"{in_spec} is no commit in {code_repo}",
                      repo=code_repo)
        close_out_rulings.rule_entry(slice_dir, "A3", "fixed", commit=in_spec)
        assert entry_of(slice_dir, "A3")["strike"]["commit"] == in_spec


def test_rule_without_a_commit_runs_no_git_and_needs_no_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 3)
        outside = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=slice_dir,
                                 capture_output=True, text=True)
        assert outside.returncode != 0, "the slice folder must sit outside any repo"
        code, _, err = run_cli("rule", slice_dir, "A1", "--did", "closed")
        assert code == 0, err
        assert entry_of(slice_dir, "A1")["strike"]["commit"] is None
        code, _, err = run_cli("rule", slice_dir, "A2", "--did", "closed", "--commit", " ")
        assert code == 0, err
        assert entry_of(slice_dir, "A2")["strike"]["commit"] is None
        # a commit asked for there is refused: there is no repo to find it in
        _rule_refused(slice_dir, "A3", "abc1234", "abc1234 is no commit in",
                      "not a git repository")


def test_rule_again_checks_a_new_commit_and_replaces_the_strikes():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _ruled_slice(tmp, 2)
        spec = _tracking(slice_dir.parent.parent, _bare(tmp))
        first = _commit(spec, "fix.txt", push=True)
        code, _, err = _rule(slice_dir, "A1", first)
        assert code == 0, err
        close_out_edits.strike_entry(slice_dir, "A2", "fixed", by="wrap-up", commit=first,
                                     date="2026-11-01")
        close_out_rulings.rule_entry(slice_dir, "A2", "fixed it")
        # the commit the strike holds is not checked again: no git runs for it
        nowhere = Path(tmp) / "nowhere"
        _rule_refused(slice_dir, "A1", first, "rule changes nothing on A1: it records "
                      f"that done already — fixed in {first}", repo=nowhere)
        close_out_rulings.rule_entry(slice_dir, "A2", "fixed it, and its test", commit=first,
                                     repo=nowhere)
        assert entry_of(slice_dir, "A2")["notes"][-1]["text"] == [
            "what was done replaced — was: fixed it"]
        # a new commit is checked as a first one is
        again = _commit(spec, "again.txt")
        _rule_refused(slice_dir, "A1", again, f"{again} is not on origin/main")
        git(spec, "push", "-q")
        today = close_out_store._today()
        code, _, err = _rule(slice_dir, "A1", again)
        assert code == 0, err
        a1 = entry_of(slice_dir, "A1")
        assert a1["ruling"]["did"] == f"fixed in {again}"
        assert a1["strike"] == {"reason": f"fixed in {again}", "by": "the operator's ruling",
                                "date": today, "commit": again}
        assert a1["notes"] == [{"by": "the operator's ruling", "date": today,
                                "text": [f"what was done replaced — was: fixed in {first}"],
                                "history": "ruling"}]
        # the wrap-up's strike keeps its reason and date, and takes the new commit
        close_out_rulings.rule_entry(slice_dir, "A2", "fixed it, and its test", commit=again)
        a2 = entry_of(slice_dir, "A2")
        assert a2["ruling"]["did"] == "fixed it, and its test"
        assert a2["strike"] == {"reason": "fixed", "by": "wrap-up", "date": "2026-11-01",
                                "commit": again}
        assert a2["notes"][-1]["text"] == [
            f"what was done replaced — was: fixed it, and its test ({first})"]


# -- close, and the fates of the entries --------------------------------------

def test_closing_the_report_keeps_why_the_table_closed_an_entry():
    """A report with nothing to ask is closed at once, and an entry the
    table closed keeps the route its labels took in its strike's reason,
    which the record shows: once struck, no route is computed for it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))           # B1
        close_out_store.append_entry(slice_dir, "event", "resumed", "b", consequence="none")  # E1
        assert close_out_routes.route(entry_of(slice_dir, "B1"))[0] == "closed:fault"
        assert close_out_rulings.close_report(slice_dir, by="run-slice",
                                              date="2026-10-31") == (2, [])
        assert entry_of(slice_dir, "B1")["strike"]["reason"] == (
            "closed with the report, 2026-10-31, as the table routed it: it needs a fault")
        assert entry_of(slice_dir, "E1")["strike"]["reason"] == (
            "closed with the report, 2026-10-31")
        close_out_document.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "as the table routed it: it needs a fault; struck by run-slice" in record


def _struck(reason, commit=None, did=None):
    return {"strike": {"reason": reason, "commit": commit},
            "ruling": {"answer_lines": {"answer": "Agree"}, "did": did} if did else None}


def test_an_entrys_fate_is_fixed_carded_or_closed_and_the_report_counts_them():
    fixed = [_struck("fixed by the wrap-up in `abc1234`", "abc1234"),
             _struck("fixed in the fixes pass", "def5678", did="fixed in the fixes pass"),
             _struck("resolved by consult 1", "0a1b2c3")]
    carded = [_struck("folded into slice 041 (slices/backlog/041_x/)", "9f8e7d6"),
              _struck("deferred to t9 by Pilot"),
              _struck("carded as P-12", did="carded as P-12"),
              _struck("done by pvginkel: carded on Operator Action ANS-276",
                      did="carded on Operator Action ANS-276"),
              _struck("started as the Pilot project https://pilot.example/projects/draft-7",
                      did="started as the Pilot project https://pilot.example/projects/draft-7")]
    closed = [_struck("closed with the report, 2026-11-02"),
              _struck("closed by the operator (they carded it themselves)",
                      did="closed by the operator (they carded it themselves)"),
              _struck("closed, P-222 already carrying it", did="closed, P-222 already carrying it"),
              _struck("closed: no Pilot project for this", did="closed: no Pilot project for this"),
              _struck("struck: a duplicate of B1")]
    for want, entries in (("fixed", fixed), ("carded", carded), ("closed", closed)):
        for entry in entries:
            assert close_out_rulings.entry_fate(entry) == want, entry
    every = fixed + carded + closed
    assert close_out_rulings.fates({"entries": every}) == {
        "entries": 13, "fixed": 3, "carded": 5, "closed": 5}
    # a live entry in a report not closed: no fate is told yet
    assert close_out_rulings.fates({"entries": [*every, {"strike": None}]}) is None
    assert close_out_rulings.fates({"entries": [], "closed": {"date": "2026-11-02"}}) == {
        "entries": 0, "fixed": 0, "carded": 0, "closed": 0}


def test_closing_the_report_keeps_its_fates_in_the_slices_run_records():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        data = Path(tmp) / "plugin-data"
        folder = run_records.run_records_dir(slice_dir, data_dir=data)
        folder.mkdir(parents=True)
        (folder / "slice.json").write_text(json.dumps({"slice": slice_dir.name,
                                                       "card": "P-9"}))
        close_out_store.init_report(slice_dir)
        for headline in ("the status line is wrong", "the log says nothing"):
            close_out_store.append_entry(slice_dir, "event", headline, "It is.",
                                         provenance="witnessed: the run loop")
        b1 = store(slice_dir)["entries"][0]["id"]
        close_out_edits.strike_entry(slice_dir, b1, "fixed in `abc1234`", by="wrap-up",
                                     commit="abc1234", date="2026-11-01")
        was = plugin_install.plugin_data_dir
        plugin_install.plugin_data_dir = lambda tools_dir=None: data
        try:
            assert close_out_rulings.close_report(slice_dir, date="2026-11-02") == (1, [])
        finally:
            plugin_install.plugin_data_dir = was
        facts = json.loads((folder / "slice.json").read_text())
        assert facts["card"] == "P-9", "the keys the loops wrote stay"
        assert facts["close_out"] == {"entries": 2, "fixed": 1, "carded": 0, "closed": 1}
        assert facts["updated_at"] and "plugin_version" in facts


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
