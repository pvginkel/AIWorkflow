"""Tests for asks — the store of a stage's asks, the answers read into it, and the command.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_asks.py` or via pytest.
"""

import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import asks_checks  # noqa: E402
import asks_document  # noqa: E402
from asks_checks import AskError  # noqa: E402
from testkit_asks import T1, T2, clock, every_kind, with_answer  # noqa: E402


def run_cli(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = asks.main([str(a) for a in argv])
            except SystemExit as e:      # argparse's own usage errors
                code = e.code
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


def scratch_slice(tmp) -> Path:
    slice_dir = Path(tmp) / "slices" / "031_phone_layout"
    slice_dir.mkdir(parents=True)
    return slice_dir


def test_absorb_reads_an_undo_as_an_open_ask_again():
    store = every_kind()
    text = asks_document.render(store)
    asks.absorb(store, with_answer(text, "Q2", ["answer: Ada", "by: bob"]))
    assert store["entries"][3]["answer_lines"] == {"answer": "Ada", "by": "bob"}
    assert asks.absorb(store, text)[3] == "Q2  open"
    assert "answer_lines" not in store["entries"][3]


def test_absorb_refuses_a_document_that_is_not_the_stores():
    store = every_kind()
    text = asks_document.render(store)
    other = asks.new_store("Other")
    asks.append(other, "question", "Q", "Body.")
    for doc, says in [
        (asks_document.render(other), "ask D1 has no block in the document"),
        (text.replace("id=A2", "id=A9"), "block A9 is no ask of the store"),
        (text.replace("```question id=Q2", "```action id=Q2"),
         "ask Q2 is a question in the store and an action in the document"),
    ]:
        try:
            asks.absorb(store, doc)
        except AskError as e:
            assert says in str(e), (says, str(e))
        else:
            raise AssertionError(says)


# ---------------------------------------------------------------- the store and its checks

def test_append_numbers_by_the_kinds_letter_and_refuses_a_taken_id():
    store = asks.new_store("Ids")
    assert [asks.append(store, k, "H", "B.", **f) for k, f in [
        ("decision", {"proposal": "p"}), ("question", {}), ("decision", {"proposal": "p"}),
        ("action", {})]] == ["D1", "Q1", "D2", "A1"]
    assert asks.append(store, "decision", "H", "B.", id="R7", proposal="p") == "R7"
    for kwargs, says in [({"id": "D2"}, "holds an ask D2 already"),
                         ({"id": "a b"}, "is not letters, digits")]:
        try:
            asks.append(store, "decision", "H", "B.", proposal="p", **kwargs)
        except AskError as e:
            assert says in str(e), str(e)
        else:
            raise AssertionError(says)
    assert len(store["entries"]) == 5


def test_amend_replaces_fields_keeps_id_and_kind_and_leaves_a_refused_ask_alone():
    store = every_kind()
    asks.amend(store, "D1", options="", recommend="", proposal="keep it stacked")
    entry = store["entries"][0]
    assert (entry["id"], entry["kind"], entry["proposal"]) == ("D1", "decision",
                                                               "keep it stacked")
    assert "options" not in entry and "recommend" not in entry
    before = json.dumps(store)
    for fields, says in [({"recommend": "Nope"}, "`recommend` with no options"),
                         ({"kind": "question"}, "amend changes no kind"),
                         ({"headline": ""}, "the headline is empty")]:
        try:
            asks.amend(store, "D1", **fields)
        except AskError as e:
            assert says in str(e), str(e)
        else:
            raise AssertionError(says)
    assert json.dumps(store) == before
    asks.amend_frame(store, summary="", step="t9", for_="ada")
    assert ("summary" not in store, store["step"], store["for"]) == (True, "t9", "ada")


def test_render_file_writes_beside_the_store_and_never_over_an_answered_document():
    with tempfile.TemporaryDirectory() as tmp:
        path = asks.create(scratch_slice(tmp), "requirements", "Requirements")
        with asks.editing(path) as store:
            asks.append(store, "question", "Who owns the copy", "Nobody is named.")
        doc = asks.render_file(path)
        assert doc == path.with_suffix(".md") and doc.read_text() == asks_document.render(
            asks.load(path))
        assert asks.render_file(doc) == doc            # unanswered: rendered again
        doc.write_text(with_answer(doc.read_text(), "Q1", ["answer: Ada", "by: bob"]))
        try:
            asks.render_file(path)
        except AskError as e:
            assert "carries answers (Q1)" in str(e), str(e)
        else:
            raise AssertionError("rendered over an answered document")
        assert asks.absorb_file(doc) == ["Q1  answered by bob: Ada"]
        assert asks.load(path)["entries"][0]["answer_lines"] == {"answer": "Ada",
                                                                 "by": "bob"}


def test_next_path_numbers_after_every_file_in_asks():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = scratch_slice(tmp)
        assert asks.next_path(slice_dir, "requirements").name == "1-requirements.json"
        (slice_dir / "asks").mkdir()
        (slice_dir / "asks" / "2-plan-questions.md").write_text("")
        assert asks.next_path(slice_dir, "x").name == "3-x.json"
        try:
            asks.next_path(slice_dir, "Bad Slug")
        except AskError as e:
            assert "lower-case words" in str(e)
        else:
            raise AssertionError("a bad slug")


def test_store_of_resolves_a_document_to_its_store():
    assert asks.store_of("/s/asks/1-r.md") == Path("/s/asks/1-r.json")
    assert asks.store_of("/s/asks/1-r.json") == Path("/s/asks/1-r.json")
    assert asks.document_of("/s/asks/1-r.json") == Path("/s/asks/1-r.md")


# ---------------------------------------------------------------- the CLI

def test_the_cli_writes_renders_and_absorbs_a_document():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = scratch_slice(tmp)
        code, out, err = run_cli("init", slice_dir, "requirements", "--title", "Requirements",
                                 "--summary", "What slice 031 builds", "--step", "t2",
                                 "--context", "-", stdin="The slice adds the layout.\n")
        assert code == 0, err
        store = Path(out.strip())
        assert store == slice_dir / "asks" / "1-requirements.json"
        code, out, err = run_cli("append", store, "--kind", "decision", "--headline",
                                 "Which layout the phone gets", "--body", "-",
                                 "--option", "Stacked", "one column", "--option", "Tabs",
                                 "--recommend", "Stacked", stdin="Two are possible.\n")
        assert (code, out) == (0, "D1\n"), err
        code, out, err = run_cli("append", store, "--kind", "action", "--headline",
                                 "Restart the store", "--body", "It is stale.", "--due",
                                 "test", "--check", "env pilot-store running")
        assert (code, out) == (0, "A1\n"), err
        code, out, err = run_cli("note", store, "D1", "--by", "plan-preparer", "--text",
                                 "Tabs hide the timeline.", "--date", "2026-10-30")
        assert (code, out) == (0, "D1 noted\n"), err
        code, out, err = run_cli("render", store.with_suffix(".md"))
        assert (code, out) == (0, f"{store.with_suffix('.md')}\n"), err
        text = store.with_suffix(".md").read_text()
        assert "  - Stacked: one column\n  - Tabs\nrecommend: Stacked\n" in text
        assert "**plan-preparer, 2026-10-30.** Tabs hide the timeline." in text
        assert "due" not in text
        store.with_suffix(".md").write_text(with_answer(
            with_answer(text, "D1", ["answer: Tabs", "by: ada", "at: 2026-10-30T10:00:00Z"]),
            "A1", ["done: 2026-10-30T11:00:00Z", "by: ada"]))
        code, out, err = run_cli("absorb", store.with_suffix(".md"))
        assert (code, out) == (0, "D1  answered by ada: Tabs\nA1  done by ada\n"), err
        code, out, err = run_cli("list", store)
        assert out == ("D1  decision  Which layout the phone gets  [answered by ada: Tabs]\n"
                       "A1  action  Restart the store  [done by ada]\n"), out
        code, out, err = run_cli("show", store, "A1")
        assert out.startswith("A1 — action, done by ada, due before the test\n"
                              "## Restart the store\n"), out
        assert "check: env pilot-store running\ndone: 2026-10-30T11:00:00Z\nby: ada\n```" \
            in out, out


def test_an_ask_is_stamped_when_put_and_keeps_the_time_through_every_rewrite():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = scratch_slice(tmp)
        with clock(T1):
            path = asks.create(slice_dir, "requirements", "Requirements",
                               summary="What slice 031 builds")
            code, out, err = run_cli("append", path, "--kind", "decision", "--headline",
                                     "Which layout", "--body", "Two.", "--option", "Stacked",
                                     "--option", "Tabs")
            assert (code, out) == (0, "D1\n"), err
            with asks.editing(path) as store:
                asks.append(store, "question", "Who owns the copy", "Nobody is named.")
        assert [e["put_at"] for e in asks.load(path)["entries"]] == [T1, T1]
        with clock(T2):
            code, _, err = run_cli("amend", path, "D1", "--recommend", "Tabs")
            assert code == 0, err
            code, _, err = run_cli("note", path, "Q1", "--by", "x", "--text", "A note.")
            assert code == 0, err
            doc = asks.render_file(path)
            text = doc.read_text()
            assert T1 not in text and "put_at" not in text
            doc.write_text(with_answer(text, "D1", ["answer: Tabs", "by: ada"]))
            asks.absorb_file(doc)
            with asks.editing(path) as store:
                asks.amend_frame(store, step="t3")
        entries = asks.load(path)["entries"]
        assert entries[0]["recommend"] == "Tabs" and entries[0]["answer_lines"]
        assert [e["put_at"] for e in entries] == [T1, T1]
        code, out, _ = run_cli("show", path)
        assert code == 0 and T1 not in out and "put_at" not in out


def test_a_store_from_before_the_put_time_validates_renders_and_stays_without_one():
    stamped = every_kind()
    old = json.loads(json.dumps(stamped))
    for entry in old["entries"]:
        del entry["put_at"]
    assert asks_checks.problems(old) == [] and asks_checks.problems(stamped) == []
    assert asks_document.render(old) == asks_document.render(stamped)
    assert asks.show_view(old) == asks.show_view(stamped)
    asks.amend(old, "D1", recommend="Tabs")
    asks.note(old, "Q2", "x", "A note.", date="2026-10-30")
    assert not any("put_at" in e for e in old["entries"])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "1-old.json"
        asks.save(path, old)
        assert asks.load(path) == old


def test_the_cli_amends_clears_and_refuses_with_exit_2():
    with tempfile.TemporaryDirectory() as tmp:
        store = asks.create(scratch_slice(tmp), "requirements", "Requirements",
                            summary="S", step="t2")
        assert run_cli("append", store, "--kind", "decision", "--headline", "H", "--body",
                       "B.", "--option", "a", "--option", "b", "--recommend", "a")[0] == 0
        code, out, err = run_cli("amend", store, "D1", "--clear", "options", "--clear",
                                 "recommend", "--proposal", "do a")
        assert (code, out) == (0, "D1 amended\n"), err
        assert asks.load(store)["entries"][0]["proposal"] == "do a"
        code, out, err = run_cli("amend", store, "--clear", "step", "--title", "New")
        assert (code, out) == (0, "the document amended\n"), err
        assert "step" not in asks.load(store) and asks.load(store)["title"] == "New"
        for argv, says in [
            (("amend", store, "--proposal", "x"), "amended with its id"),
            (("amend", store, "D1", "--title", "x"), "amended with no id"),
            (("amend", store, "D1", "--clear", "summary"), "amended with no id"),
            (("append", store, "--kind", "decision", "--headline", "H", "--body", "B."),
             "a decision carries `options` or a `proposal`"),
            (("append", store, "--kind", "question", "--headline", "H", "--body", "B.",
              "--option", "a", "b", "c"), "at most one line of text"),
            (("append", store, "--kind", "action", "--headline", "H", "--body", "-",
              "--proposal", "-"), "only one argument reads stdin"),
            (("amend", store, "D1", "--proposal", "do a\nthen b"),
             "`--proposal` is one line"),
            (("append", store, "--kind", "decision", "--headline", "H", "--body", "B.",
              "--proposal", "x" * (asks_checks.PROPOSAL_MAX + 1)),
             f"is {asks_checks.PROPOSAL_MAX + 1} characters, and a proposal is a line of at most "
             f"{asks_checks.PROPOSAL_MAX}"),
            (("absorb", Path(tmp) / "none.md"), "cannot be read"),
            (("list", Path(tmp) / "none.json"), "does not exist"),
        ]:
            code, out, err = run_cli(*argv, stdin="x")
            assert code == 2 and err.startswith("Error: ") and says in err, (argv, err)


def test_the_cli_refuses_an_authors_line_number_and_the_loops_api_does_not():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = scratch_slice(tmp)
        code, _, err = run_cli("init", slice_dir, "q", "--title", "T", "--context",
                               "As run_loop.py:40 shows.")
        assert code == 2 and "the context cites a line by its number" in err, err
        store = asks.create(slice_dir, "requirements", "Requirements")
        for argv, says in [
            (("--body", "B, see x.py:3."), "the body cites"),
            (("--body", "B.", "--proposal", "change y.py:3-9"), "`--proposal` cites"),
            (("--body", "B.", "--headline", "H at z.md:4"), "the headline cites"),
        ]:
            args = ["append", store, "--kind", "action", "--headline", "H", *argv]
            if "--proposal" not in argv:
                args += ["--proposal", "do it"]
            code, _, err = run_cli(*args)
            assert code == 2 and says in err, (argv, err)
        assert asks.load(store)["entries"] == []
        # a command's output in a fenced block is evidence, not a citation
        assert run_cli("append", store, "--kind", "question", "--headline", "H", "--body",
                       "It failed:\n\n```\ntests/test_x.py:45: AssertionError\n```\n")[0] == 0
        # the loops' API quotes tool output and is not checked
        with asks.editing(store) as data:
            eid = asks.append(data, "question", "H2", "The gate said x.py:3.")
        # an amend is checked on what it changes, never on what it leaves
        code, _, err = run_cli("amend", store, eid, "--headline", "Another")
        assert code == 0, err
        code, _, err = run_cli("amend", store, eid, "--body", "Now y.py:3.")
        assert code == 2 and "the body cites" in err, err
        code, _, err = run_cli("note", store, eid, "--by", "me", "--text", "and w.py:1")
        assert code == 2 and "the note cites" in err, err
        assert run_cli("note", store, eid, "--by", "me", "--text", "and `def w(`")[0] == 0


def test_the_cli_refuses_an_authors_escaped_or_cut_short_quote_and_the_loops_api_does_not():
    line = '<PackageReference Include="MQTTnet" Version="5.0.1.1416" />'
    escaped = '"' + line.replace('"', '\\"') + '"'
    with tempfile.TemporaryDirectory() as tmp:
        store = asks.create(scratch_slice(tmp), "requirements", "Requirements")
        code, _, err = run_cli("append", store, "--kind", "question", "--headline", "H",
                               "--body", f"Foo.csproj holds {escaped}.")
        assert code == 2 and "the body quotes" in err, err
        assert "with a backslash before a double quote" in err, err
        assert asks.load(store)["entries"] == []
        # the same line in a backtick span, as it stands in the file, passes
        code, out, err = run_cli("append", store, "--kind", "question", "--headline", "H",
                                 "--body", f"Foo.csproj holds `{line}`.")
        assert code == 0, err
        eid = out.strip()
        code, _, err = run_cli("note", store, eid, "--by", "me", "--text",
                               'it reads "var now = DateTime.Now.ToString(" first')
        assert code == 2 and "the note quotes" in err, err
        assert "ends in an opening parenthesis or quote mark" in err, err
        # the loops' API quotes tool output and is not checked
        with asks.editing(store) as data:
            asks.append(data, "question", "H2", f"The build said {escaped}.")


def test_the_cli_takes_the_opening_and_bounds_the_context():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = scratch_slice(tmp)
        code, out, err = run_cli(
            "init", slice_dir, "requirements", "--title", "Requirements", "--step", "t3",
            "--premise", "The card says X.", "It is Y.", "So no phase.",
            "--out-of-scope", "UTF-16 input.", "--phases", "3", "--repo", "Pebble",
            "--repo", "PebbleSpecs", "--tests", "Four tests change.")
        assert code == 0, err
        store = Path(out.strip())
        data = asks.load(store)
        assert data["premises"] == [{"premise": "The card says X.", "fact": "It is Y.",
                                     "changes": "So no phase."}]
        assert data["out_of_scope"] == ["UTF-16 input."]
        assert data["size"] == {"phases": 3, "repos": ["Pebble", "PebbleSpecs"],
                                "tests": "Four tests change."}
        # a size amended in part keeps the rest; a clear removes a field
        assert run_cli("amend", store, "--repo", "Pebble")[0] == 0
        assert asks.load(store)["size"] == {"phases": 3, "repos": ["Pebble"],
                                            "tests": "Four tests change."}
        assert run_cli("amend", store, "--clear", "out-of-scope", "--clear", "premises")[0] == 0
        assert {"out_of_scope", "premises"}.isdisjoint(asks.load(store))
        long = "x" * (asks_checks.OPENING_MAX + 1)
        for argv, says in [
            (("--context", "One.", "--context", "Two."), "the context is one line"),
            (("--context", "One.\nTwo."), "the context is one line"),
            (("--context", long), f"the context is {asks_checks.OPENING_MAX + 1} characters"),
            (("--premise", "A.", long, "C."), "premise 1's fact is"),
            (("--out-of-scope", long), "out-of-scope line 1 is"),
            (("--tests", long), "the size's tests is"),
            (("--premise", "See x.py:3.", "B.", "C."), "a `--premise` cites a line"),
        ]:
            code, _, err = run_cli("amend", store, *argv)
            assert code == 2 and says in err, (argv, err)
        code, _, err = run_cli("init", slice_dir, "other", "--title", "T", "--phases", "2")
        assert code == 2 and "the size names no repository" in err, err


def test_the_docstring_lists_every_verb():
    listed = re.findall(r"^  ([a-z]+) {2,}", asks.__doc__, re.M)
    parser = asks.build_parser()
    verbs = next(a for a in parser._actions if a.dest == "command").choices
    assert listed == list(verbs), (listed, list(verbs))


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
