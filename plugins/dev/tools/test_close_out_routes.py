"""Tests for close_out_routes — the two tables, a row a test, the stage of the slice that a `for`
names, and a card that its author proposes.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_routes.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_document  # noqa: E402
import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_labels  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    FOR_PLANNED,
    IMPROVEMENT,
    SEEDED_PLAN,
    STATE,
    _owed,
    answer,
    entry_of,
    fix_labels,
    imp_labels,
    make_slice,
    places,
    plan,
    report,
    route_of,
    run_cli,
    with_flags,
)

# -- routes: what should be fixed ---------------------------------------------

def E(kind, grade=None, labels=None, **kw):
    """An entry as the store holds one, for the route function."""
    return {"id": "X1", "kind": kind, "grade": grade, "labels": labels,
            "consequence": kw.get("consequence"), "strike": kw.get("strike"),
            "wrap_up": kw.get("wrap_up"), "proposal": kw.get("proposal")}


def R(entry, touched=None):
    return close_out_routes.route(entry, touched)[0]


def test_row_1_an_action_comes_to_the_operator_whatever_its_labels():
    assert R(E("action", labels=fix_labels(fix="one-edit", **{"for": "012"}))) \
        == "operator:action"
    assert close_out_routes.route(E("action", labels=fix_labels()))[1] == "to you — an action"


def test_row_10_what_is_left_is_closed_on_its_ground():
    cases = {
        "closed:no-impact": (fix_labels(trigger="fault", impact="none", signal="none"),
                             "closed — it has no impact"),
        "closed:fault": (fix_labels(trigger="fault"), "closed — it needs a fault"),
        "closed:future-change": (fix_labels(trigger="future-change"),
                                 "closed — it cannot show with the code as it is"),
        "closed:loud": (fix_labels(trigger="ordinary-condition", signal="loud"),
                        "closed — it is loud on an ordinary condition"),
    }
    for key, (labels, words) in cases.items():
        assert close_out_routes.route(E("defect", labels=labels)) == (key, words)
    # the ground is the first that fits: no impact before the fault
    assert R(E("defect", labels=fix_labels(trigger="none"))) == "closed:no-impact"


def test_row_2_a_decision_comes_to_the_operator():
    assert R(E("decision", labels=fix_labels(trigger="none", impact="none",
                                             signal="none"))) == "operator:decision"
    assert close_out_routes.route(E("decision", labels={}))[1] == "to you — a decision"


def test_row_3_an_event_that_describes_no_problem_is_the_record():
    none = {"trigger": "none", "impact": "none", "signal": "none"}
    assert close_out_routes.route(E("event", labels=none)) == ("record", "the record")
    assert R(E("event", labels=fix_labels(trigger="none"))) == "record"
    assert R(E("event", labels=fix_labels(impact="none", signal="none"))) == "record"
    # An event that describes a problem goes down the table like a defect.
    assert R(E("event", labels=fix_labels(fix="one-edit"))) == "wrap-up:fix"


def test_row_4_input_for_a_later_slice_folds_before_row_6():
    lab = fix_labels(fix="one-edit", **{"for": "012"})
    assert close_out_routes.route(E("defect", labels=lab)) == (
        "wrap-up:fold", "the wrap-up — fold into slice 012")
    # 4 before 5: the repo elsewhere does not matter to a fold.
    assert R(E("defect", labels=lab), touched={"Ansible"}) == "wrap-up:fold"


def test_row_5_a_fix_in_a_repo_the_slice_did_not_touch():
    touched = {"KubeCoder"}
    shows = fix_labels(repo="HelmCharts")
    assert close_out_routes.route(E("defect", labels=shows), touched) == (
        "card:table", "card request — the fix lives in HelmCharts, which the slice did "
                      "not touch")
    quiet = fix_labels(trigger="fault", impact="degraded", repo="HelmCharts")
    assert close_out_routes.route(E("defect", labels=quiet), touched) == (
        "closed:elsewhere", "closed — the fix lives in HelmCharts, which the slice did "
                            "not touch")
    # severe, or graded major, asks for the card where it would have closed
    assert R(E("defect", labels={**quiet, "impact": "severe"}), touched) == "card:table"
    assert R(E("defect", "major", labels=quiet), touched) == "card:table"
    # an unknown trigger counts as one that shows
    assert R(E("defect", labels={**quiet, "trigger": "unknown"}), touched) == "card:table"
    # loud on an ordinary condition does not show as row 8 says
    loud = fix_labels(trigger="ordinary-condition", signal="loud", repo="HelmCharts")
    assert R(E("defect", labels=loud), touched) == "closed:elsewhere"
    # 5 before 6: an easy fix elsewhere is still elsewhere
    assert R(E("defect", labels={**shows, "fix": "one-edit"}), touched) == "card:table"
    # the repo the slice touched, no repo label, or no run record: row 5 never fits
    assert R(E("defect", labels={**quiet, "repo": "KubeCoder"}), touched) == "closed:fault"
    no_repo = dict(quiet)
    del no_repo["repo"]
    assert R(E("defect", labels=no_repo), touched) == "closed:fault"
    assert R(E("defect", labels=quiet), None) == "closed:fault"


def test_repo_none_is_no_repository_and_no_card_routing_needs_one_for_it():
    """AnsibleSpecs slice 067's E5: an event whose fix was a manual act on a
    phone, written `--repo none`, was asked for a card in a repository
    called "none". `none`, in any case, is no repository: row 5, and the
    second table's card for a repository elsewhere, never fit it, and the
    entry routes as the slice's own."""
    touched = {"KubeCoder"}
    for none in ("none", "None", "NONE"):
        shows = fix_labels(repo=none)
        assert R(E("defect", labels=shows), touched) == "wrap-up:fix-or-card"
        assert R(E("defect", labels={**shows, "fix": "one-edit"}), touched) == "wrap-up:fix"
        quiet = fix_labels(trigger="fault", impact="degraded", repo=none)
        assert R(E("defect", labels=quiet), touched) == "closed:fault"
        assert R(E("defect", labels={**quiet, "impact": "severe"}), touched) == \
            "operator:risk"
        assert R(E("defect", "major", labels=quiet), touched) == "operator:risk"
        assert R(E("improvement", labels=imp_labels(repo=none)), touched) == \
            "wrap-up:improvement"
        assert R(E("improvement", labels=imp_labels(repo=none, prevents="severe")),
                 touched) == "wrap-up:improvement"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        # E5's shape: an event with a problem, its fix a manual act — valid, and
        # stored as `none`
        event = with_flags(DEFECT, kind="event", trigger="normal-use", repo="None",
                           headline="the phone kept the old VPN profile")
        code, out, err = run_cli("append", slice_dir, *event)
        assert (code, out) == (0, "E1\n"), err
        assert entry_of(slice_dir, "E1")["labels"]["repo"] == "none"
        assert route_of(slice_dir, "E1")[0] == "wrap-up:fix-or-card"
        assert "· in no repository" in close_out_labels._triage_words(entry_of(slice_dir, "E1"))
        # a card request for a repository elsewhere, relabelled `none`, is no longer one
        run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))    # B1
        assert route_of(slice_dir, "B1")[0] == "card:table"
        code, _, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up", "--note",
                               "the fix is a setting changed by hand", "--repo", "NONE")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["repo"] == "none"
        assert route_of(slice_dir, "B1")[0] == "wrap-up:fix-or-card"
        assert places(slice_dir) == {"For the wrap-up": ["E1", "B1"]}
    # the help says when to use it, on every verb that takes the label
    for verb in ("append", "amend", "relabel"):
        assert ("    --repo: the repository the fix lives in, by its directory name; none "
                "for a fix or an event that lives in no repository, such as a manual act"
                ) in close_out.verb_usage(verb).splitlines(), verb


def test_row_6_prose_and_easy_fixes_go_to_the_wrap_up_to_fix():
    assert close_out_routes.route(E("prose", labels=fix_labels(fix="design", area="sensitive",
                                                               trigger="fault"))) == (
        "wrap-up:fix", "the wrap-up — fix")
    for fix in ("one-edit", "several-places"):
        assert R(E("defect", labels=fix_labels(fix=fix))) == "wrap-up:fix"
        assert R(E("test-gap", labels=fix_labels(fix=fix, trigger="future-change"))) \
            == "wrap-up:fix"
    # a sensitive area is not an easy fix: it falls through to row 8
    assert R(E("defect", labels=fix_labels(fix="one-edit", area="sensitive"))) \
        == "wrap-up:fix-or-card"
    # 6 before 7: an easy fix is made even with an unknown impact
    assert R(E("defect", labels=fix_labels(fix="one-edit", impact="unknown"))) \
        == "wrap-up:fix"


def test_row_7_an_unknown_trigger_or_impact_goes_to_the_wrap_up_to_look():
    assert close_out_routes.route(E("defect", labels=fix_labels(trigger="unknown"))) == (
        "wrap-up:look", "the wrap-up — look: its trigger is unknown")
    assert close_out_routes.route(E("defect", labels=fix_labels(impact="unknown")))[1] == \
        "the wrap-up — look: its impact is unknown"
    assert close_out_routes.route(E("defect", labels=fix_labels(trigger="unknown",
                                                                impact="unknown")))[1] == \
        "the wrap-up — look: its trigger and impact are unknown"
    # 7 before 8: normal use with an impact unknown is looked at, not fixed
    assert R(E("defect", labels=fix_labels(impact="unknown"))) == "wrap-up:look"


def test_row_8_by_trigger_and_signal():
    for trigger in ("normal-use", "ordinary-condition", "fault", "future-change"):
        for signal in ("loud", "silent", "unknown"):
            key = R(E("defect", labels=fix_labels(trigger=trigger, signal=signal,
                                                  impact="degraded")))
            eight = trigger == "normal-use" or (trigger == "ordinary-condition"
                                                and signal != "loud")
            assert (key == "wrap-up:fix-or-card") == eight, (trigger, signal, key)
    assert close_out_routes.route(E("defect", labels=fix_labels()))[1] == \
        "the wrap-up — fix within its bar, or ask for a card"
    # no impact is not row 8, in normal use or not
    assert R(E("defect", labels=fix_labels(impact="none", signal="none"))) == \
        "closed:no-impact"


def test_row_9_severe_or_major_comes_to_the_operator_where_it_would_close():
    severe = fix_labels(trigger="fault", impact="severe")
    assert close_out_routes.route(E("defect", labels=severe)) == (
        "operator:risk", "to you — a risk: severe, in place of a close")
    graded = fix_labels(trigger="future-change", impact="degraded")
    assert close_out_routes.route(E("test-gap", "major", labels=graded)) == (
        "operator:risk", "to you — a risk: graded major, in place of a close")
    loud = fix_labels(trigger="ordinary-condition", signal="loud", impact="severe")
    assert R(E("defect", labels=loud)) == "operator:risk"
    # severe needs a trigger: nothing that could show is closed, severe or not
    assert R(E("defect", labels=fix_labels(trigger="none", impact="severe"))) == \
        "closed:no-impact"
    # 8 before 9: severe in normal use is the wrap-up's to fix or card
    assert R(E("defect", labels=fix_labels(impact="severe"))) == "wrap-up:fix-or-card"


# -- routes: what could be better ---------------------------------------------

def test_improvement_row_1_input_for_a_later_slice_folds():
    lab = imp_labels(**{"for": "031"})
    assert close_out_routes.route(E("improvement", labels=lab)) == (
        "wrap-up:fold", "the wrap-up — fold into slice 031")


def test_improvement_row_2_a_small_change_is_the_wrap_ups():
    for change in ("adjust", "remove"):
        for size in ("one-edit", "several-places"):
            assert close_out_routes.route(E("improvement", labels=imp_labels(
                change=change, size=size))) == (
                "wrap-up:improvement", "the wrap-up — a small change, within its bar")
    # elsewhere: a card when it prevents something severe or is graded major
    touched = {"Ansible"}
    assert R(E("improvement", labels=imp_labels()), touched) == "closed:elsewhere"
    assert R(E("improvement", labels=imp_labels(prevents="severe")), touched) == \
        "card:table"
    assert R(E("improvement", "major", labels=imp_labels()), touched) == "card:table"
    # a product call, a design, or an addition is not a small change
    assert R(E("improvement", labels=imp_labels(product_call="yes"))) == \
        "operator:improvement"
    assert R(E("improvement", labels=imp_labels(size="design"))) == "operator:improvement"


def test_improvement_row_3_an_unfelt_addition_that_prevents_something_severe():
    for felt in ("after-change", "after-incident", "not-observable"):
        lab = imp_labels(change="add", size="design", felt=felt, prevents="severe")
        assert close_out_routes.route(E("improvement", labels=lab)) == (
            "operator:risk", "to you — a risk: severe, in place of a close")
    lab = imp_labels(change="add", size="design", felt="after-change")
    assert close_out_routes.route(E("improvement", "major", labels=lab))[1] == \
        "to you — a risk: graded major, in place of a close"


def test_improvement_row_4_an_unfelt_addition_is_closed():
    lab = imp_labels(change="add", size="design", felt="after-incident", prevents="broken")
    assert close_out_routes.route(E("improvement", labels=lab)) == (
        "closed:unfelt",
        "closed — it adds something for a benefit that is not felt in use")


def test_improvement_row_5_the_rest_comes_to_the_operator():
    for lab in (imp_labels(change="add", felt="in-use"),
                imp_labels(change="add", felt="unknown"),      # unknown is not unfelt
                imp_labels(change="adjust", size="investigate"),
                imp_labels(change="unknown")):
        assert close_out_routes.route(E("improvement", labels=lab)) == (
            "operator:improvement", "to you — an improvement")


def test_improvement_rows_in_order():
    # 1 before 2, 2 before 3: a small change that prevents something severe
    # is still the wrap-up's; 3 before 4 on severity alone.
    assert R(E("improvement", labels=imp_labels(**{"for": "012"}))) == "wrap-up:fold"
    assert R(E("improvement", labels=imp_labels(prevents="severe"))) == \
        "wrap-up:improvement"
    add = imp_labels(change="add", felt="after-change", size="one-edit")
    assert R(E("improvement", labels=add)) == "closed:unfelt"
    assert R(E("improvement", labels={**add, "prevents": "severe"})) == "operator:risk"


# The slice folders as `slice_stages` gives them: 012 unplanned, 051 planned
# or running, 002 run already, 007 the slice itself; no folder holds 077.
PENDING = {12: ("012", "unplanned"), 51: ("051", "planned"), 2: ("002", "past"),
           7: ("007", "own")}
HELD_77 = ("operator:held", "to you — for slice 077, which no folder holds yet: hold it "
           "for that slice")


def test_a_for_routes_by_the_stage_of_the_slice_it_names_in_both_tables():
    for kind, lab, without in (
            ("defect", fix_labels(fix="one-edit", area="plain"), "wrap-up:fix"),
            ("improvement", imp_labels(), "wrap-up:improvement")):
        def at(target, touched=None, lab=lab, kind=kind):
            return close_out_routes.route(E(kind, labels={**lab, "for": target}), touched,
                                          PENDING)
        # still unplanned: the fold, as without the slices to look at
        assert at("012") == ("wrap-up:fold", "the wrap-up — fold into slice 012")
        assert at("12")[0] == at("012_later_slice")[0] == "wrap-up:fold"
        # planned or running: its run never reads slice.md — to the operator
        assert at("051") == FOR_PLANNED
        assert at("51")[0] == at("051_x")[0] == "operator:action"
        # no longer to run: the route the labels give without `for`
        assert at("002")[0] == without
        assert at("002") == close_out_routes.route(E(kind, labels=lab), None, PENDING)
        # ...down to the rows below the fold: the repo elsewhere
        assert at("002", touched={"Ansible"})[0] in ("card:table", "closed:elsewhere")
        # the slice itself, and a value that names no slice: as without `for`
        assert at("007")[0] == at("none")[0] == without
        # no folder at all: held until triage creates the slice
        assert at("077") == HELD_77
        # without the slices to look at, every `for` folds
        assert R(E(kind, labels={**lab, "for": "051"})) == "wrap-up:fold"
        assert close_out_routes.table_route(E(kind, labels={**lab, "for": "051"}), None,
                                            PENDING) == FOR_PLANNED


def test_a_for_naming_a_slice_its_preparer_seeded_folds_in_both_tables():
    seeded = {**PENDING, 61: ("061", "planning")}
    for kind, lab in (("defect", fix_labels(fix="one-edit", area="plain")),
                      ("improvement", imp_labels())):
        def at(target, lab=lab, kind=kind):
            return close_out_routes.table_route(E(kind, labels={**lab, "for": target}), None,
                                                seeded)
        assert at("061") == ("wrap-up:fold", "the wrap-up — fold into slice 061")
        assert at("61")[0] == at("061_seeded")[0] == "wrap-up:fold"
        assert close_out_routes.route(E(kind, labels={**lab, "for": "061"}), None, seeded) \
            == at("061")
    # through append, in a spec tree: written as the folder writes it, asked a fold
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=())
        folder = slice_dir.parent / "backlog" / "061_seeded"
        folder.mkdir()
        (folder / "plan.md").write_text(SEEDED_PLAN)
        assert close_out_labels.normalise_for({"for": "61"}, slice_dir) == {"for": "061"}
        close_out_store.init_report(slice_dir)
        code, out, err = run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))
        assert code == 0, err
        code, out, err = run_cli("append", slice_dir, *with_flags(
            IMPROVEMENT, **{"for": "061_seeded"}))
        assert code == 0, err
        assert [entry_of(slice_dir, eid)["labels"]["for"] for eid in ("B1", "I1")] \
            == ["061", "061"]
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "I1") == (
            "wrap-up:fold", "the wrap-up — fold into slice 061")
        assert [(e["id"], a) for e, a in close_out_worklist.worklist(slice_dir)] == [
            ("B1", "fold — fold it into slice 061"), ("I1", "fold — fold it into slice 061")]


def test_a_for_folds_only_into_a_slice_still_unplanned_and_a_finished_one_drops_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        root = slice_dir.parent
        plan(root / "051_planned", how="plan")
        close_out_store.init_report(slice_dir)
        easy = with_flags(DEFECT, fix="one-edit", area="plain")
        run_cli("append", slice_dir, *with_flags(easy, **{"for": "12"}))           # B1
        run_cli("append", slice_dir, *with_flags(easy, **{"for": "51"}))           # B2
        assert [(e["id"], a.split(" — ")[0]) for e, a in close_out_worklist.worklist(slice_dir)] \
            == [("B1", "fold"), ("B2", "vet")]
        counts = close_out_worklist.entry_counts(slice_dir)
        assert (counts["to you"], counts["wrap-up"]) == (1, 1)
        assert route_of(slice_dir, "B2") == FOR_PLANNED
        assert route_of(slice_dir, "B1") == ("wrap-up:fold",
                                             "the wrap-up — fold into slice 012")
        # 012 runs and is completed: B1 goes where its other labels send it
        (root / "012_later_slice").rename(root / "completed" / "012_later_slice")
        assert [(e["id"], a.split(" — ")[0]) for e, a in close_out_worklist.worklist(slice_dir)] \
            == [("B1", "fix"), ("B2", "vet")]
        assert route_of(slice_dir, "B1") == ("wrap-up:fix", "the wrap-up — fix")
        assert FOR_PLANNED[1] in close_out_document.show_view(slice_dir, ["B2"])


def test_unlabelled_struck_and_the_wrap_ups_marks():
    assert close_out_routes.route(E("defect")) == ("unlabelled",
                                                   "none yet — the entry has no labels")
    assert R(E("improvement")) == "unlabelled"
    # a kind the tool labels itself is never unlabelled
    assert R(E("event", consequence="none.")) == "record"
    assert R(E("event", consequence="the operator waits")) == "wrap-up:look"
    struck = {"reason": "dup", "by": None, "date": "2026-09-30", "commit": None}
    assert R(E("defect", labels=fix_labels(), strike=struck)) == "record"
    card = {"outcome": "card", "by": "wrap-up", "date": "2026-09-30", "text": ["x"]}
    left = {**card, "outcome": "left"}
    for labels in (fix_labels(), fix_labels(trigger="fault"),
                   fix_labels(trigger="fault", impact="severe")):
        assert close_out_routes.route(E("defect", labels=labels, wrap_up=card)) == (
            "card:wrap-up", "card request — the wrap-up asks for a card")
    assert close_out_routes.route(E("defect", labels=fix_labels(), wrap_up=left)) == (
        "closed:left", "closed — the wrap-up looked and left it")
    assert R(E("defect", labels=fix_labels(trigger="unknown"), wrap_up=left)) == \
        "closed:left"
    # left leaves every route that is not the wrap-up's as the table has it
    assert R(E("defect", labels=fix_labels(trigger="fault", impact="severe"),
               wrap_up=left)) == "operator:risk"
    assert R(E("defect", labels=fix_labels(trigger="fault"), wrap_up=left)) == \
        "closed:fault"
    assert R(E("action", labels={}, wrap_up=left)) == "operator:action"


# -- routes: a card its author proposes ---------------------------------------

# PilotApp slice 030's B1 and B2, its first close-out through Pilot
# (2026-11-01): the table closed both "it needs a fault", and their authors
# had proposed a card.
B1_030 = {"kind": "defect", "grade": "minor",
          "labels": fix_labels(trigger="fault", impact="broken", area="sensitive",
                               repo="PilotApp"),
          "proposal": "card — a retry cap for the turn-end read's own refusals, ruled "
                      "with its failed read's finality in view",
          "wrap_up": {"outcome": "left", "by": "wrap-up", "date": "2026-11-01",
                      "text": ["Checked the trigger the close rests on, needs a fault … "
                               "It holds."]}}
B2_030 = {"kind": "defect", "grade": "minor",
          "labels": fix_labels(trigger="fault", impact="degraded", repo="PilotApp"),
          "proposal": "card: give the halt file's calls the write-back's capped retry "
                      "(RefusalWaits), then say on the work item's line that the stop "
                      "could not be asked for"}
CARD_REQUEST = "card request — its author proposes a card"
CARD_FAULT = ("card:author",
              f"{CARD_REQUEST}; the table alone would close it: it needs a fault")
CARD_LEFT = ("card:author", f"{CARD_REQUEST}; the wrap-up looked and left it")


def test_every_close_is_a_card_request_where_its_author_proposes_a_card():
    assert close_out_routes.route(E(**B1_030)) == CARD_FAULT
    assert close_out_routes.route(E(**B2_030)) == CARD_FAULT
    # the table's own route, so the wrap-up is asked to vet it, not to check it
    assert close_out_routes.table_route(E(**{**B1_030, "wrap_up": None})) == CARD_FAULT
    # without the card proposed, the table closes them as it did
    assert R(E(**{**B1_030, "proposal": None})) == "closed:fault"
    assert R(E(**{**B2_030, "proposal": None})) == "closed:fault"
    card = "card: give it a design"
    for labels, ground in (
            (fix_labels(trigger="future-change"), "it cannot show with the code as it is"),
            (fix_labels(trigger="ordinary-condition", signal="loud"),
             "it is loud on an ordinary condition"),
            (fix_labels(trigger="fault", impact="none", signal="none"), "it has no impact")):
        assert close_out_routes.route(E("defect", labels=labels, proposal=card)) == (
            "card:author", f"{CARD_REQUEST}; the table alone would close it: {ground}")
    elsewhere = fix_labels(trigger="fault", impact="degraded", repo="HelmCharts")
    assert close_out_routes.route(E("defect", labels=elsewhere, proposal=card), {"KubeCoder"}) \
        == ("card:author", f"{CARD_REQUEST}; the table alone would close it: the fix "
                           "lives in HelmCharts, which the slice did not touch")
    unfelt = imp_labels(change="add", size="design", felt="after-incident",
                        prevents="broken")
    assert close_out_routes.route(E("improvement", labels=unfelt, proposal=card)) == (
        "card:author", f"{CARD_REQUEST}; the table alone would close it: it adds "
                       "something for a benefit that is not felt in use")
    # what the table sent to the wrap-up, which looked and left it
    left = {"outcome": "left", "by": "wrap-up", "date": "2026-11-01", "text": ["x"]}
    assert close_out_routes.route(E("defect", labels=fix_labels(), proposal=card,
                                    wrap_up=left)) == CARD_LEFT
    assert R(E("defect", labels=fix_labels(trigger="unknown"), proposal=card,
               wrap_up=left)) == "card:author"
    assert R(E("defect", labels=fix_labels(), wrap_up=left)) == "closed:left"
    assert close_out_routes.report_section("card:author") == "Card requests"


def test_what_strikes_or_routes_an_entry_first_wins_over_its_authors_card():
    card = "card: give it a design"
    for reason in ("fixed", "folded into slice 012"):
        struck = {"reason": reason, "by": "wrap-up", "date": "2026-11-01", "commit": None}
        assert close_out_routes.route(E(**{**B2_030, "strike": struck})) == ("record", "the record")
    # what the table gives the wrap-up stays its: it fixes or folds first
    assert R(E("defect", labels=fix_labels(fix="one-edit"), proposal=card)) == "wrap-up:fix"
    assert R(E("defect", labels=fix_labels(fix="one-edit", **{"for": "012"}),
               proposal=card)) == "wrap-up:fold"
    assert R(E("defect", labels=fix_labels(), proposal=card)) == "wrap-up:fix-or-card"
    assert R(E("defect", labels=fix_labels(trigger="unknown"), proposal=card)) == \
        "wrap-up:look"
    assert R(E("improvement", labels=imp_labels(), proposal=card)) == "wrap-up:improvement"
    # a risk stays the operator's; a card the table asks for stays the table's
    assert R(E("defect", labels=fix_labels(trigger="fault", impact="severe"),
               proposal=card)) == "operator:risk"
    assert R(E("defect", "major", labels=fix_labels(trigger="fault"), proposal=card)) == \
        "operator:risk"
    assert R(E("defect", labels=fix_labels(repo="HelmCharts"), proposal=card),
             {"KubeCoder"}) == "card:table"
    assert R(E("action", labels={}, proposal=card)) == "operator:action"
    assert R(E("event", labels=fix_labels(trigger="none"), proposal=card)) == "record"
    # the wrap-up's card and word marks as before
    mark = {"by": "wrap-up", "date": "2026-11-01", "text": ["x"]}
    assert close_out_routes.route(E(**{**B2_030, "wrap_up": {**mark, "outcome": "card"}})) == (
        "card:wrap-up", "card request — the wrap-up asks for a card")
    assert R(E(**{**B2_030, "wrap_up": {**mark, "outcome": "word"}})) == "operator:word"


def test_only_a_proposal_that_opens_card_and_a_colon_or_dash_asks_for_a_card():
    fault = fix_labels(trigger="fault")
    for proposal in ("Card it in PilotApp", "carding is not worth it", "fix now: one edit",
                     "Card it: it needs a design.", "no card: it needs a fault", "cards: x",
                     "card - x", "", None):
        assert R(E("defect", labels=fault, proposal=proposal)) == "closed:fault", proposal
    for proposal in ("Card: a design", "CARD — a design", "card:a design", "card —a design",
                     "card : a design", "  card:\n a design"):
        assert close_out_routes.route(E("defect", labels=fault, proposal=proposal)) == \
            CARD_FAULT, proposal


CARD_VET = ("vet — a card its author asks for: before the operator reads it, what a "
            "command settles, and its section the card it files (`restate`)")


def test_slice_030s_card_proposals_come_to_the_operator_as_card_requests():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="030_turn_end_read")
        (slice_dir / "state.json").write_text(json.dumps(
            {"phases": {"1": {"landed": {"root": "/work/PilotApp"}}}}))
        close_out_store.init_report(slice_dir)
        base = with_flags(DEFECT, trigger="fault", repo="PilotApp", severity="minor")
        for flags in (with_flags(base, impact="broken", proposal=B1_030["proposal"]),
                      with_flags(base, impact="degraded", area="plain",
                                 proposal=B2_030["proposal"]),
                      with_flags(base, impact="degraded", area="plain",
                                 proposal="Close it: it needs a fault.")):
            code, _, err = run_cli("append", slice_dir, *flags)              # B1, B2, B3
            assert code == 0, err
        # the wrap-up vets the two its authors card; it checks no close
        assert {e["id"]: a for e, a in close_out_worklist.worklist(slice_dir)} == {
            "B1": CARD_VET, "B2": CARD_VET}
        close_out_wrap_up.leave_entry(slice_dir, "B1", "wrap-up", B1_030["wrap_up"]["text"][0],
                                      date="2026-11-01")
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B2"]
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "B2") == CARD_FAULT
        assert route_of(slice_dir, "B3")[0] == "closed:fault"
        assert places(slice_dir) == {"Card requests": ["B1", "B2"], "Closed": ["B3"]}
        run_cli("append", slice_dir, *ACTION)                                    # A1
        close_out_document.render_report(slice_dir)
        doc = report(slice_dir)
        blocks = asks_document.read_back(doc)
        assert {bid: b["kind"] for bid, b in blocks.items()} == {
            "A1": "action", "B1": "decision", "B2": "decision"}
        assert "the cards asked for\"\n" in doc
        for entry in (B1_030, B2_030):
            assert entry["proposal"] in doc
        assert "**Route:**" not in doc
        record = (slice_dir / "close-out-record.md").read_text()
        asked = record[record.index("## Asked"):record.index("## Closed")]
        closed = record[record.index("## Closed"):]
        assert "### B1 — " not in closed and "### B2 — " not in closed
        assert "### B3 — " in closed and "**Route:** closed — it needs a fault" in closed
        # the table's reason rides on the record's Route line, since a section
        # carries no note: after the heading, before the trail
        for eid in ("B1", "B2"):
            assert (f"### {eid} — controller: the status line is wrong · minor\n\n"
                    f"**Route:** {CARD_FAULT[1]}") in asked, eid
        assert (f"**Route:** {CARD_FAULT[1]}\n\n**wrap-up, 2026-11-01.** looked and left "
                "it: Checked the trigger") in asked
        # any other asked entry carries none
        a1 = asked[asked.index("### A1 — "):asked.index("### B1 — ")]
        assert "**Route:**" not in a1
        shown = close_out_document.show_view(slice_dir, ["B1", "B2"])
        assert shown.count(f"**Route:** {CARD_FAULT[1]}") == 2
        # ruled on, it keeps it, after the ruling
        answer(slice_dir, "B2", answer="Agree", by="pvginkel")
        answer(slice_dir, "A1", answer="Done", by="pvginkel")
        close_out_document.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        ruled = record[record.index("## Ruled"):record.index("## Asked")]
        assert (f"### B2 — controller: the status line is wrong · minor\n\n**Ruling:** "
                f"answer: Agree · by pvginkel\n\n**Route:** {CARD_FAULT[1]}") in ruled
        assert "### A1 — " in ruled and ruled.count("**Route:**") == 1
        # closed with the report, a card request is not one the table closed
        close_out_rulings.close_report(slice_dir, by="pvginkel", date="2026-11-02")
        assert entry_of(slice_dir, "B1")["strike"]["reason"] == \
            "closed with the report, 2026-11-02"
        assert entry_of(slice_dir, "B3")["strike"]["reason"] == \
            "closed with the report, 2026-11-02, as the table routed it: it needs a fault"


# -- routes: the repositories the slice touched -------------------------------

def test_a_repo_a_pending_phase_targets_is_not_elsewhere():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # P1 landed in KubeCoder; P2, still in its rounds, targets a GitHub clone
        (slice_dir / "state.json").write_text(json.dumps({
            "phases": {"1": {"landed": {"root": "/work/KubeCoder"}},
                       "2": {"status": "in_progress"}},
            "target_roots": ["/work/scratch/ElasticsearchDeploy"]}))
        touched = close_out_slices.touched_repos(slice_dir)
        shows = fix_labels(repo="ElasticsearchDeploy")
        quiet = fix_labels(trigger="fault", impact="degraded",
                           repo="ElasticsearchDeploy")
        assert R(E("defect", labels=shows), touched) == "wrap-up:fix-or-card"
        assert R(E("defect", labels=quiet), touched) == "closed:fault"
        assert R(E("improvement", labels=imp_labels(repo="ElasticsearchDeploy")),
                 touched) == "wrap-up:improvement"
        # a repo in neither the landed nor the targeted roots still is
        assert R(E("defect", labels={**shows, "repo": "HelmCharts"}), touched) == \
            "card:table"
        assert R(E("defect", labels={**quiet, "repo": "HelmCharts"}), touched) == \
            "closed:elsewhere"


def test_a_repo_label_is_read_by_the_last_part_of_its_path_in_any_case():
    """As a `Target:` line has it, or an absolute path: it was another repository,
    and a sensitive entry on it held nothing."""
    state = {"phases": {"1": {"landed": {"root": "/work/Lib"}}}}
    for written, slices_own in (("../Lib", True), ("/work/Lib/", True), ("lib", True),
                                ("github:acme/LIB", True), ("../MyLib", False),
                                ("Lib/sub", False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            close_out_store.init_report(slice_dir)
            (slice_dir / "state.json").write_text(json.dumps(state))
            code, _, err = run_cli("append", slice_dir, *with_flags(
                DEFECT, area="sensitive", repo=written))
            assert code == 0, err
            assert bool(_owed(slice_dir)) is slices_own, written
            assert (route_of(slice_dir, "B1")[0] != "card:table") is slices_own, written


def test_a_fix_in_the_spec_repo_is_the_wrap_ups_not_a_card_request():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "PilotAppSpecs" / "slices" / "completed" / "030_x"
        slice_dir.mkdir(parents=True)
        (slice_dir / "state.json").write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}}}}))
        touched = close_out_slices.touched_repos(slice_dir)
        prose = fix_labels(fix="one-edit", area=None, repo="PilotAppSpecs")
        assert close_out_routes.route(E("prose", labels=prose), touched) == (
            "wrap-up:fix", "the wrap-up — fix")
        # a repo the slice did not touch is still elsewhere
        assert R(E("prose", labels={**prose, "repo": "HelmCharts"}), touched) == \
            "card:table"


def test_the_route_follows_the_repositories_the_state_names():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))
        assert places(slice_dir) == {"For the wrap-up": ["B1"]}
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        assert route_of(slice_dir, "B1") == (
            "card:table", "card request — the fix lives in HelmCharts, which the slice "
                          "did not touch")
        # with no proposal of its own, the document proposes the card the route asks for
        close_out_document.render_report(slice_dir)
        assert ("```decision id=B1\nproposal: \"Card it for HelmCharts: the fix lives "
                "there, and this slice did not touch it.\"\n```") in report(slice_dir)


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
