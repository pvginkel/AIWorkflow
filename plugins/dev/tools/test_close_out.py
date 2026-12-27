"""Tests for close_out — the command: its verbs and their arguments, the line that a dispatch
carries, and the labels it prints.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out.py` or via pytest.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_labels  # noqa: E402
from testkit_close_out import run_cli  # noqa: E402


def test_dispatch_line_is_the_text_with_the_labels_and_the_verbs_usage_in_it():
    report_md = "/specs/slices/007_x/close-out.md"
    line = close_out.dispatch_line(report_md)
    tool = str(Path(close_out.__file__).resolve())
    assert line.startswith(f"The slice's close-out report is {report_md}, rendered from "
                           "its store,\nclose-out.json, once, at the run's end. Write to it "
                           f"only through `python3 {tool}\n<verb> {report_md} …` —")
    assert ("`append`, `note`, `strike`, and `amend <id>\n--amended-by <who> --note "
            "<why>`, which corrects an entry and keeps the old\ntext as a note: any of "
            "`append`'s flags but --kind, each replacing its\nfield, or `--replace <old> "
            "<new>` for one passage; `list`\nshows what is there") in line
    # the flags of its own that it names are the ones it cannot go without
    _, subs = close_out.build_parser()
    assert [a.option_strings[0] for a in subs["amend"]._actions
            if a.required and a.option_strings] == ["--amended-by", "--note"]
    # a consult reads an entry in full through the tool, never the store's JSON
    assert ("`list`\nshows what is there (ids, headlines, Consequence lines) and "
            "`show <id>…` an\nentry in full, read-only (body, notes, proposal, options) "
            "—\nnever edit either file by hand") in line
    assert ("— never where the entry goes. "
            f"`python3 {tool} labels` prints\nwhat each label means —") in line
    assert ("The labels each\nkind carries, every one of them, `unknown` where you "
            "cannot tell:\n" + close_out_labels.kind_labels_text()
            + "\n" + close_out_labels.LABEL_PAIRING
            + "\nThe verbs take:\n" + close_out.verb_usage("append", "note", "strike")
            + "\nThe report is about the work;") in line
    # every verb the line names to write with has its arguments in it
    for verb in ("append", "note", "strike"):
        assert f"close_out.py {verb} <close-out.md>" in line, verb
    assert "close_out.py note <close-out.md> <id> --by BY --text TEXT" in line
    assert "--reason REASON [--by BY]" in line
    assert "unnote" not in line and "unstrike" not in line
    assert line.endswith("goes to the `fieldnotes` MCP tool\n`post` instead.")


def test_dispatch_line_without_relabel_does_not_offer_it():
    report_md = "/specs/slices/007_x/close-out.md"
    line = close_out.dispatch_line(report_md)
    assert close_out.dispatch_line(report_md, relabel=False) == line
    assert "for one passage; `list`\nshows what is there" in line
    assert "`relabel <id>" not in line and "close_out.py relabel" not in line


def test_dispatch_line_with_relabel_offers_it_and_its_arguments():
    report_md = "/specs/slices/007_x/close-out.md"
    line = close_out.dispatch_line(report_md, relabel=True)
    assert ("for one passage; `relabel <id> --by <who> --note\n"
            "<what you found>` corrects an entry's labels where you can show they are\n"
            "wrong, whoever appended it: the tool routes an entry from its labels,\n"
            "never from a note; `list`\nshows what is there") in line
    assert ("\nThe verbs take:\n"
            + close_out.verb_usage("append", "note", "strike", "relabel")
            + "\nThe report is about the work;") in line
    assert "close_out.py relabel <close-out.md> <id> --by BY --note NOTE" in line
    # the rest is the line without it
    assert line.replace(close_out.DISPATCH_RELABEL, "", 1).replace(
        "\n" + close_out.verb_usage("relabel"), "", 1) == close_out.dispatch_line(report_md)


def test_verb_usage_renders_append_compactly_with_its_help_strings():
    block = close_out.verb_usage("append")
    lines = block.splitlines()
    assert lines[0].startswith("close_out.py append <close-out.md> --kind {action,decision,"
                               "event,defect,prose,test-gap,improvement} --headline HEADLINE")
    assert " [-h]" not in block
    assert "--section" not in block
    assert "[--repo NAME]" in lines[0] and "[--for SLICE]" in lines[0]
    assert "[--product-call {yes,no}]" in lines[0]
    assert ("--consequence CONSEQUENCE [--proposal PROPOSAL] [--option LABEL [LINE ...]] "
            "[--recommend LABEL] [--check CHECK] [--due {merge,test,push,close}] "
            "[--provenance") in lines[0]
    assert len(lines) == 1 + 25
    for flag, help_ in (
            ("--kind", "what the entry is — it decides which of the labels below the "
                       "entry carries"),
            ("--body", "entry body, or - for stdin"),
            ("--proposal", "what you would do about it and why, in a sentence or two, in "
                           "a ruling's words (card: … · fix now · fold into <slice> · "
                           "close · do it), one line of at most 300 characters — the "
                           "operator reads it with the headline and the Consequence; one "
                           "that opens `card:` makes a card request where the table would "
                           "close the entry; required for an action and an improvement, "
                           "refused on a decision"),
            ("--option", "a decision's option, or an answer an action asks "
                                    "for: the label, then one line saying what it is or "
                                    "costs; repeat it for each — a decision puts two or "
                                    "more"),
            ("--recommend", "a decision: the label of the option you would pick — "
                            "required for a decision, in place of --proposal"),
            ("--check", "an action: the fact that shows it done — `env <NAME>`, `file "
                        "<repo>:<path>`, `origin <repo> <branch>:<path> contains <text>`, "
                        "`slice <NNN> completed`, or `manual` where none captures it; "
                        "repeat it for each fact. `<repo>` is `.` for the repo the run "
                        "starts from, `../<Repo>` for one beside it, as in `file "
                        "../PilotApp:package.json`; one that is no existing directory is "
                        "refused. Never a commit or an environment. An action owed before "
                        "the run needs one"),
            ("--due", "what must not happen before the entry is dealt with: the phase's "
                      "merge, the test phase, the push, or the report's close"),
            ("--by", "who appends — role, phase and round"),
            ("--for", "the number of another slice that should take the entry — one "
                      "still to run, or one the plan names that triage has not created "
                      "yet, for which the operator is asked to hold it — never the slice "
                      "being run; leave it out for an entry about this one. One already "
                      "planned or running brings the entry to the operator, since that "
                      "run never reads slice.md"),
            ("--prevents", "improvement: the worst it would prevent")):
        assert f"    {flag}: {help_}" in lines, flag
    wrap_up = close_out.verb_usage("show", "restate", "propose").splitlines()
    assert wrap_up[0] == "close_out.py show <close-out.md> [<id> ...] [--card]"
    assert ("close_out.py restate <close-out.md> <id> --by BY --headline HEADLINE "
            "--body BODY [--consequence CONSEQUENCE] [--provenance PROVENANCE] "
            "[--date DATE]") in wrap_up
    assert ("close_out.py propose <close-out.md> <id> --by BY --text TEXT "
            "[--card | --word] [--date DATE]") in wrap_up
    for help_ in ("    --by: who proposes",
                  "    --text: what Agree does, in a ruling's words, one line of at most "
                  "300 characters, or - for stdin",
                  "    --card: the wrap-up asks for a card, the entry restated as the card; "
                  "it becomes a card request",
                  "    --headline: the section's heading: the ask, as the operator reads it"):
        assert help_ in wrap_up, help_
    notes = close_out.verb_usage("list", "note", "strike")
    assert notes.splitlines()[0] == "close_out.py list <close-out.md>"
    assert "    <id>: the entry's id, like B3" in notes
    assert "slice:" not in notes and "<close-out.md>:" not in notes


def test_verb_usage_puts_the_positionals_right_after_the_verb():
    # argparse renders positionals last; agents read the line as the call's
    # shape and typed a trailing `slice` literally or put the id first.
    strike = close_out.verb_usage("strike").splitlines()
    assert strike[0] == ("close_out.py strike <close-out.md> <id> --reason REASON "
                         "[--by BY] [--commit COMMIT] [--date DATE]")
    assert strike[1] == "    <id>: the entry's id, like B3"
    assert close_out.verb_usage("rule").splitlines()[0] == (
        "close_out.py rule <close-out.md> <id> --did DID [--commit COMMIT] [--repo REPO] "
        "[--date DATE]")
    assert close_out.verb_usage("note").splitlines()[0].startswith(
        "close_out.py note <close-out.md> <id> --by BY --text TEXT")
    # The CLI's own usage — what an argument error prints — has the same shape.
    _, subs = close_out.build_parser()
    assert subs["strike"].format_usage().startswith(
        "usage: close_out.py strike <close-out.md> <id> [-h] --reason REASON")


def test_labels_prints_the_contracts_labels_section():
    code, out, _ = run_cli("labels")
    assert code == 0
    doc = close_out.CONTRACT_DOC.read_text()
    assert out.startswith("## The labels\n")
    assert out.rstrip("\n") in doc
    assert "\n## " not in out


def test_the_template_and_the_tool_agree_on_the_sections_and_the_verbs():
    doc = close_out.TEMPLATE_DOC.read_text()
    skeleton = re.search(r"^```markdown\n(# Close-out record.*?)^```", doc,
                         re.S | re.M).group(1)
    assert re.findall(r"^## (.+)$", skeleton, re.M) == list(close_out_document.RECORD_SECTIONS)
    verbs_doc = doc[doc.index("## The verbs"):]
    in_doc = re.findall(r"^\| `([a-z-]+)` \|", verbs_doc, re.M)
    _, subs = close_out.build_parser()
    assert sorted(in_doc) == sorted(subs)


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
