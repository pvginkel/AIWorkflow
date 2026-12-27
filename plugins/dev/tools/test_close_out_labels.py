"""Tests for close_out_labels — the vocabulary, held against the contract's own page, and what
`append` refuses of an entry's labels.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_labels.py` or via pytest.
"""

import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_labels  # noqa: E402
import close_out_store  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    IMPROVEMENT,
    _refused,
    entry_of,
    make_slice,
    places,
    route_of,
    run_cli,
    with_flags,
)


def test_kind_labels_are_what_append_refuses_without():
    # The block a dispatch carries is rendered from REQUIRED and
    # EVENT_PROBLEM — the tables check_labels refuses from.
    assert close_out_labels.kind_labels_text().splitlines() == [
        "  action, decision: --trigger, --impact and --signal",
        "  event: --trigger, --impact and --signal; with an --impact other than "
        "none also --fix, --area and --repo",
        "  defect, test-gap: --trigger, --impact, --signal, --fix, --area and --repo",
        "  prose: --trigger, --impact, --signal, --fix and --repo",
        "  improvement: --benefit, --felt, --change, --size, --product-call, "
        "--prevents, --area and --repo"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        for kind, line in (("decision", "--trigger, --impact and --signal"),
                           ("prose", "--fix and --repo")):
            errors = close_out_labels.check_labels(kind, {}, "none", slice_dir)
            assert errors and line in errors[0], (kind, errors)


def _labels_section():
    doc = close_out.CONTRACT_DOC.read_text()
    start = doc.index("\n## The labels\n")
    return doc[start:doc.index("\n## ", start + 1)]


def test_the_contract_and_the_tool_agree_on_every_label_value():
    section = _labels_section()
    ticked = set(re.findall(r"`([^`]+)`", section))
    accepted = {v for values in close_out_labels.LABELS.values() if values for v in values}
    accepted |= set(close_out_labels.KINDS)
    missing = accepted - ticked
    assert not missing, f"values the tool accepts that the contract does not name: {missing}"
    # every value the section's tables name — the value column of the label
    # tables, the kind column of the kinds table — is one the tool accepts
    named: dict[str, set[str]] = {}
    label = None
    for row in re.findall(r"^\|(.+)\|\s*$", section, re.M):
        cells = [c.strip() for c in row.split("|")]
        if set(cells[0]) <= set("-: ") or cells[0] in ("kind", "label"):
            continue
        first = re.findall(r"`([^`]+)`", cells[0])
        if len(cells) == 3 and cells[1] in close_out_labels.KINDS.values():
            named.setdefault("kind", set()).update(first)
            continue
        if len(cells) >= 3 and (first or label):
            if first and (first[0] in close_out_labels.LABELS):
                label = first[0]
            if label:
                named.setdefault(label, set()).update(re.findall(r"`([^`]+)`", cells[1]))
    assert named["kind"] == set(close_out_labels.KINDS)
    for label, values in named.items():
        if label == "kind":
            continue
        allowed = close_out_labels.LABELS[label]
        assert allowed is not None or not values, label
        assert values <= set(allowed or ()), (label, values - set(allowed or ()))
    assert set(named) >= set(close_out_labels.LABELS) - {"repo", "for"} | {"kind"}


# -- append: the refusals -------------------------------------------------------

def test_append_refuses_a_missing_label_naming_every_flag_and_the_kind():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        err = _refused(slice_dir, with_flags(DEFECT, fix=None, repo=None),
                       "a defect carries", "missing: --fix and --repo")
        assert err.count("Error:") == 1
        _refused(slice_dir, with_flags(DEFECT, kind="prose", area=None, repo=None),
                 "a prose carries", "missing: --repo")
        # an event with an impact owes the fix, the area and the repo
        event = with_flags(DEFECT, kind="event", fix=None, area=None, repo=None)
        _refused(slice_dir, event, "missing: --fix, --area and --repo")
        _refused(slice_dir, with_flags(IMPROVEMENT, felt=None), "an improvement carries",
                 "missing: --felt")
        # an action needs trigger, impact and signal only
        code, out, _ = run_cli("append", slice_dir, *ACTION)
        assert code == 0 and out.strip() == "A1"
        # an event that describes no problem needs no fix
        code, out, _ = run_cli("append", slice_dir, *with_flags(
            DEFECT, kind="event", consequence="none", trigger="none", impact="none",
            signal="none", fix=None, area=None, repo=None))
        assert code == 0 and out.strip() == "E1"


def test_append_refuses_a_label_of_the_other_family():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, with_flags(IMPROVEMENT, trigger="fault"),
                 "--trigger: not a label of an improvement")
        _refused(slice_dir, with_flags(DEFECT, benefit="user", felt="in-use"),
                 "--benefit and --felt: not a label of a defect")


def test_append_refuses_an_impact_that_contradicts_the_consequence():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for none in ("none", "None.", "**none** — cosmetic", "`none`: stale pointer"):
            _refused(slice_dir, with_flags(DEFECT, consequence=none),
                     "--impact broken over a --consequence that opens with none")
        _refused(slice_dir, with_flags(DEFECT, impact="none", signal="none"),
                 "--impact none over a --consequence that is not none")
        # "nonetheless" is not none; impact unknown goes with either
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, consequence="nonetheless the status is wrong"))
        assert code == 0, err
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, consequence="none", impact="unknown", signal="unknown"))
        assert code == 0, err
        # not checked for an improvement
        code, _, err = run_cli("append", slice_dir, *with_flags(
            IMPROVEMENT, consequence="nothing breaks, it is only slower"))
        assert code == 0, err


def test_append_refuses_a_signal_that_contradicts_the_impact():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, with_flags(DEFECT, consequence="none", impact="none",
                                       signal="loud"),
                 "--signal loud with --impact none")
        _refused(slice_dir, with_flags(DEFECT, signal="none"),
                 "--signal none with --impact broken")
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, impact="unknown", signal="none"))
        assert code == 0, err


def test_append_refuses_an_improvement_of_the_workflow_and_says_where_it_goes():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, with_flags(IMPROVEMENT, benefit="workflow"),
                 "--benefit workflow", "is not an entry", "Fieldnotes",
                 "`fieldnotes` MCP tool `post`", "category `idea`")


def test_append_refuses_a_for_naming_the_slice_itself_or_one_no_longer_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        # `none` clears a relabel's `for`; an append stores no "none"
        _refused(slice_dir, with_flags(DEFECT, **{"for": "none"}),
                 "--for none names no slice",
                 "--for names another slice that should take the entry — one still "
                 "to run, or one triage has not created yet, which holds the entry "
                 "until it does — never the slice being run: leave it out for an "
                 "entry about this one; an entry for a slice already planned or "
                 "running comes to the operator, since that run never reads slice.md")
        # a completed slice is not still to run, and neither is the slice
        # itself — which the refusal names as the slice being run
        _refused(slice_dir, with_flags(DEFECT, **{"for": "2"}),
                 "--for 2: slice 002 is no longer to run — its folder is outside "
                 "slices/ and slices/backlog/ (it has run, or was cancelled)")
        for own in ("007", "7", "007_argocd_tools_presync_hook"):
            _refused(slice_dir, with_flags(DEFECT, **{"for": own}),
                     f"--for {own} is the slice being run: --for names another "
                     "slice")
        # 12, 012 and 012_slug all name 012; the backlog counts; the folder's
        # number is what the store keeps
        for given, kept in (("12", "012"), ("012", "012"), ("012_later_slice", "012"),
                            ("31", "031")):
            code, out, err = run_cli("append", slice_dir,
                                     *with_flags(DEFECT, **{"for": given}))
            assert code == 0, err
            assert entry_of(slice_dir, out.strip())["labels"]["for"] == kept
    with tempfile.TemporaryDirectory() as tmp:
        lone = Path(tmp) / "nowhere" / "007_x"
        lone.mkdir(parents=True)
        close_out_store.init_report(lone)
        _refused(lone, with_flags(DEFECT, **{"for": "12"}), "no `slices` ancestor")


def test_append_normalises_label_values_and_names_the_choices():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        code, out, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, kind="Test Gap", trigger="ordinary_condition", fix="Several places"))
        assert code == 0, err
        e = entry_of(slice_dir, out.strip())
        assert (e["id"], e["kind"]) == ("T1", "test-gap")
        assert e["labels"]["trigger"] == "ordinary-condition"
        assert e["labels"]["fix"] == "several-places"
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, impact="bad"))
        assert code == 2 and "invalid choice" in err and "degraded" in err
        # --section still takes one of the five names; --kind wins over it
        code, out, _ = run_cli("append", slice_dir, *with_flags(DEFECT, kind=None),
                               "--section", "Bugs")
        assert code == 0 and out.strip() == "B1"
        code, out, _ = run_cli("append", slice_dir, *with_flags(DEFECT, kind="prose",
                                                                area=None),
                               "--section", "Bugs")
        assert code == 0 and out.strip() == "P1"
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, kind=None))
        assert code == 2 and "--kind" in err


# -- the loops' path: the labels the tool gives -----------------------------------

def test_the_loops_entries_get_the_tools_labels_and_route_from_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        e1 = close_out_store.append_entry(slice_dir, "Notable events", "P3 bailed blocked",
                                          "venue off the wire",
                                          consequence="none — the resume took it up",
                                          provenance="witnessed — the driver")
        e2 = close_out_store.append_entry(slice_dir, "Notable events", "a finding was refuted",
                                          "b", consequence="the operator should check X")
        a1 = close_out_store.append_entry(slice_dir, "Outstanding actions",
                                          "Push HelmCharts by hand", "b",
                                          consequence="none in this run — the hold stands")
        d1 = close_out_store.append_entry(slice_dir, "Open questions and rulings", "which?",
                                          "b", consequence="the rollout waits on it")
        b1 = close_out_store.append_entry(slice_dir, "Bugs", "a bug", "b", consequence="c")
        s1 = close_out_store.append_entry(slice_dir, "Suggestions", "an idea", "b",
                                          consequence="none")
        assert (e1, e2, a1, d1, b1, s1) == ("E1", "E2", "A1", "D1", "B1", "I1")
        none = dict.fromkeys(("trigger", "impact", "signal"), "none")
        unknown = dict.fromkeys(("trigger", "impact", "signal"), "unknown")
        assert entry_of(slice_dir, "E1")["labels"] == none
        assert entry_of(slice_dir, "E2")["labels"] == unknown
        assert entry_of(slice_dir, "A1")["labels"] == none
        assert entry_of(slice_dir, "D1")["labels"] == unknown
        assert entry_of(slice_dir, "B1")["labels"] is None
        assert entry_of(slice_dir, "I1")["labels"] is None
        # the event that describes no problem is the record; the other is
        # looked at by the wrap-up
        assert places(slice_dir) == {"Comes to you": ["A1", "D1"],
                                     "For the wrap-up": ["E2"],
                                     "Unlabelled": ["B1", "I1"], "Record": ["E1"]}
        assert route_of(slice_dir, "E2")[1] == \
            "the wrap-up — look: its trigger and impact are unknown"
        # the loops' path refuses nothing about labels
        assert close_out_store.append_entry(slice_dir, "defect", "x", "b", consequence="none",
                                            labels={"impact": "broken"}) == "B2"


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
