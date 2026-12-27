"""Tests for close_out — the close-out report's store, routes and render.

A throwaway slice folder per test, under a `slices/` directory so `--for`
has slices to name; the contract and the template are read from the
plugin's own docs, so a doc edit the tool no longer agrees with fails here.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out.py` or via pytest.
"""

import contextlib
import difflib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "close_out", Path(__file__).resolve().parent / "close_out.py"
)
close_out = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(close_out)
ReportError = close_out.ReportError

import asks_checks  # noqa: E402
import asks_document  # noqa: E402

# The run loop a closed report keeps its fates through (`_keep_fates`, which
# imports it): its stubs keep every test off the operator's own data folder.
from testkit_driver import run_loop  # noqa: E402

# The suite's day is the one it was loaded on: a test asks for it more than
# once, and midnight can fall between two of its calls.
_DAY = close_out._today()
close_out._today = lambda: _DAY


def make_slice(tmp, name="007_argocd_tools_presync_hook", later=("012_later_slice",)):
    root = Path(tmp) / "specs" / "slices"
    slice_dir = root / name
    slice_dir.mkdir(parents=True)
    for other in later:
        (root / other).mkdir()
    (root / "backlog" / "031_in_the_backlog").mkdir(parents=True)
    (root / "completed" / "002_done_long_ago").mkdir(parents=True)
    return slice_dir


def run_repo(slice_dir, name="App", siblings=("PilotApp",), spec_repo="../specs"):
    """The repo the slice's run starts from, beside the spec repo it names, with
    its siblings."""
    beside = slice_dir.parents[2]
    for repo in (name, *siblings):
        (beside / repo).mkdir(exist_ok=True)
    (beside / name / ".aiworkflowrc").write_text(f'spec_repo = "{spec_repo}"\n')
    return beside / name


def report(slice_dir):
    return (slice_dir / "close-out.md").read_text()


def store(slice_dir):
    return json.loads((slice_dir / "close-out.json").read_text())


def entry_of(slice_dir, eid):
    return next(e for e in store(slice_dir)["entries"] if e["id"] == eid)


@contextlib.contextmanager
def clock(at):
    """close_out's clock stopped at `at` (`_now_iso`, the time an entry is
    created)."""
    was = close_out._now_iso
    close_out._now_iso = lambda: at
    try:
        yield
    finally:
        close_out._now_iso = was


T1 = "2026-11-15T09:30:00.123456+01:00"
T2 = "2026-11-16T14:05:07.654321+01:00"


def run_cli(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = close_out.main([str(a) for a in argv])
            except SystemExit as e:      # argparse's own usage errors
                code = e.code
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


# A defect with every label it carries, as the CLI takes them.
DEFECT = ["--kind", "defect", "--headline", "controller: the status line is wrong",
          "--body", "the body", "--consequence", "an operator reads a wrong status",
          "--provenance", "witnessed — code-reviewer, P3 r1",
          "--trigger", "ordinary-condition", "--impact", "broken", "--signal", "silent",
          "--fix", "design", "--area", "sensitive", "--repo", "KubeCoder"]
IMPROVEMENT = ["--kind", "improvement", "--headline", "drop the duplicate helper",
               "--body", "b", "--consequence", "none", "--provenance", "read — P2 r1",
               "--benefit", "code", "--felt", "not-observable", "--change", "remove",
               "--size", "one-edit", "--product-call", "no", "--prevents", "nothing",
               "--area", "plain", "--repo", "KubeCoder",
               "--proposal", "Drop it now: one caller, one edit."]


def with_flags(base, **flags):
    """`base` with each `--flag value` replaced (None drops the flag)."""
    out = list(base)
    for name, value in flags.items():
        flag = "--" + name.replace("_", "-")
        if flag in out:
            i = out.index(flag)
            del out[i:i + 2]
        if value is not None:
            out += [flag, value]
    return out


# An action and a decision: the defect's text, the three labels, a proposal.
ACTION = with_flags(DEFECT, kind="action", fix=None, area=None, repo=None,
                    proposal="Do it before the next run: one command.")
DECISION = [*with_flags(ACTION, kind="decision", proposal=None),
            "--option", "Keep it", "nothing changes",
            "--option", "Change it", "costs a release",
            "--recommend", "Keep it"]


STATE = {
    "slice": "007_argocd_tools_presync_hook",
    "created_at": "2026-08-14T19:49:12+02:00",
    "updated_at": "2026-08-14T23:53:40+02:00",
    "run_phase": "done",
    "known_phases": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"],
    "appended_phases": ["9", "10", "11"],
    "bailouts": [{"reason": "protocol_failure", "phase": None, "question": False,
                  "ts": "t"},
                 {"reason": "blocked", "phase": "3", "question": False,
                  "ts": "t"}],
    "test_rounds": 1,
    "doc_phase": {"stage": "done"},
    "phases": {"1": {"landed": {"root": "/work/KubeCoder", "base": "a", "head": "b"}},
               "2": {"landed": {"root": "/work/KubeCoderSpecs", "base": "c", "head": "d"}}},
}


# -- routes: what should be fixed ---------------------------------------------

def E(kind, grade=None, labels=None, **kw):
    """An entry as the store holds one, for the route function."""
    return {"id": "X1", "kind": kind, "grade": grade, "labels": labels,
            "consequence": kw.get("consequence"), "strike": kw.get("strike"),
            "wrap_up": kw.get("wrap_up"), "proposal": kw.get("proposal")}


def fix_labels(trigger="normal-use", impact="broken", signal="silent", fix="design",
               area="plain", repo="KubeCoder", **extra):
    labels = {"trigger": trigger, "impact": impact, "signal": signal, "fix": fix,
              "area": area, "repo": repo, **extra}
    return {k: v for k, v in labels.items() if v is not None}


def R(entry, touched=None):
    return close_out.route(entry, touched)[0]


def test_row_1_an_action_comes_to_the_operator_whatever_its_labels():
    assert R(E("action", labels=fix_labels(fix="one-edit", **{"for": "012"}))) \
        == "operator:action"
    assert close_out.route(E("action", labels=fix_labels()))[1] == "to you — an action"


def test_row_2_a_decision_comes_to_the_operator():
    assert R(E("decision", labels=fix_labels(trigger="none", impact="none",
                                             signal="none"))) == "operator:decision"
    assert close_out.route(E("decision", labels={}))[1] == "to you — a decision"


def test_row_3_an_event_that_describes_no_problem_is_the_record():
    none = {"trigger": "none", "impact": "none", "signal": "none"}
    assert close_out.route(E("event", labels=none)) == ("record", "the record")
    assert R(E("event", labels=fix_labels(trigger="none"))) == "record"
    assert R(E("event", labels=fix_labels(impact="none", signal="none"))) == "record"
    # An event that describes a problem goes down the table like a defect.
    assert R(E("event", labels=fix_labels(fix="one-edit"))) == "wrap-up:fix"


def test_row_4_input_for_a_later_slice_folds_before_row_6():
    lab = fix_labels(fix="one-edit", **{"for": "012"})
    assert close_out.route(E("defect", labels=lab)) == (
        "wrap-up:fold", "the wrap-up — fold into slice 012")
    # 4 before 5: the repo elsewhere does not matter to a fold.
    assert R(E("defect", labels=lab), touched={"Ansible"}) == "wrap-up:fold"


def test_row_5_a_fix_in_a_repo_the_slice_did_not_touch():
    touched = {"KubeCoder"}
    shows = fix_labels(repo="HelmCharts")
    assert close_out.route(E("defect", labels=shows), touched) == (
        "card:table", "card request — the fix lives in HelmCharts, which the slice did "
                      "not touch")
    quiet = fix_labels(trigger="fault", impact="degraded", repo="HelmCharts")
    assert close_out.route(E("defect", labels=quiet), touched) == (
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
        close_out.init_report(slice_dir)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        # E5's shape: an event with a problem, its fix a manual act — valid, and
        # stored as `none`
        event = with_flags(DEFECT, kind="event", trigger="normal-use", repo="None",
                           headline="the phone kept the old VPN profile")
        code, out, err = run_cli("append", slice_dir, *event)
        assert (code, out) == (0, "E1\n"), err
        assert entry_of(slice_dir, "E1")["labels"]["repo"] == "none"
        assert route_of(slice_dir, "E1")[0] == "wrap-up:fix-or-card"
        assert "· in no repository" in close_out._triage_words(entry_of(slice_dir, "E1"))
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
    assert close_out.route(E("prose", labels=fix_labels(fix="design", area="sensitive",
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
    assert close_out.route(E("defect", labels=fix_labels(trigger="unknown"))) == (
        "wrap-up:look", "the wrap-up — look: its trigger is unknown")
    assert close_out.route(E("defect", labels=fix_labels(impact="unknown")))[1] == \
        "the wrap-up — look: its impact is unknown"
    assert close_out.route(E("defect", labels=fix_labels(trigger="unknown",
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
    assert close_out.route(E("defect", labels=fix_labels()))[1] == \
        "the wrap-up — fix within its bar, or ask for a card"
    # no impact is not row 8, in normal use or not
    assert R(E("defect", labels=fix_labels(impact="none", signal="none"))) == \
        "closed:no-impact"


def test_row_9_severe_or_major_comes_to_the_operator_where_it_would_close():
    severe = fix_labels(trigger="fault", impact="severe")
    assert close_out.route(E("defect", labels=severe)) == (
        "operator:risk", "to you — a risk: severe, in place of a close")
    graded = fix_labels(trigger="future-change", impact="degraded")
    assert close_out.route(E("test-gap", "major", labels=graded)) == (
        "operator:risk", "to you — a risk: graded major, in place of a close")
    loud = fix_labels(trigger="ordinary-condition", signal="loud", impact="severe")
    assert R(E("defect", labels=loud)) == "operator:risk"
    # severe needs a trigger: nothing that could show is closed, severe or not
    assert R(E("defect", labels=fix_labels(trigger="none", impact="severe"))) == \
        "closed:no-impact"
    # 8 before 9: severe in normal use is the wrap-up's to fix or card
    assert R(E("defect", labels=fix_labels(impact="severe"))) == "wrap-up:fix-or-card"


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
        assert close_out.route(E("defect", labels=labels)) == (key, words)
    # the ground is the first that fits: no impact before the fault
    assert R(E("defect", labels=fix_labels(trigger="none"))) == "closed:no-impact"


# -- routes: what could be better ---------------------------------------------

def imp_labels(benefit="code", felt="not-observable", change="adjust", size="one-edit",
               product_call="no", prevents="nothing", area="plain", repo="KubeCoder",
               **extra):
    return {"benefit": benefit, "felt": felt, "change": change, "size": size,
            "product-call": product_call, "prevents": prevents, "area": area,
            "repo": repo, **extra}


def test_improvement_row_1_input_for_a_later_slice_folds():
    lab = imp_labels(**{"for": "031"})
    assert close_out.route(E("improvement", labels=lab)) == (
        "wrap-up:fold", "the wrap-up — fold into slice 031")


def test_improvement_row_2_a_small_change_is_the_wrap_ups():
    for change in ("adjust", "remove"):
        for size in ("one-edit", "several-places"):
            assert close_out.route(E("improvement", labels=imp_labels(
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
        assert close_out.route(E("improvement", labels=lab)) == (
            "operator:risk", "to you — a risk: severe, in place of a close")
    lab = imp_labels(change="add", size="design", felt="after-change")
    assert close_out.route(E("improvement", "major", labels=lab))[1] == \
        "to you — a risk: graded major, in place of a close"


def test_improvement_row_4_an_unfelt_addition_is_closed():
    lab = imp_labels(change="add", size="design", felt="after-incident", prevents="broken")
    assert close_out.route(E("improvement", labels=lab)) == (
        "closed:unfelt",
        "closed — it adds something for a benefit that is not felt in use")


def test_improvement_row_5_the_rest_comes_to_the_operator():
    for lab in (imp_labels(change="add", felt="in-use"),
                imp_labels(change="add", felt="unknown"),      # unknown is not unfelt
                imp_labels(change="adjust", size="investigate"),
                imp_labels(change="unknown")):
        assert close_out.route(E("improvement", labels=lab)) == (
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
FOR_PLANNED = ("operator:action", "to you — an action: slice 051 is planned or running "
               "and its run never reads slice.md; add a phase or rule on its run")


def test_a_for_routes_by_the_stage_of_the_slice_it_names_in_both_tables():
    for kind, lab, without in (
            ("defect", fix_labels(fix="one-edit", area="plain"), "wrap-up:fix"),
            ("improvement", imp_labels(), "wrap-up:improvement")):
        def at(target, touched=None, lab=lab, kind=kind):
            return close_out.route(E(kind, labels={**lab, "for": target}), touched,
                                   PENDING)
        # still unplanned: the fold, as without the slices to look at
        assert at("012") == ("wrap-up:fold", "the wrap-up — fold into slice 012")
        assert at("12")[0] == at("012_later_slice")[0] == "wrap-up:fold"
        # planned or running: its run never reads slice.md — to the operator
        assert at("051") == FOR_PLANNED
        assert at("51")[0] == at("051_x")[0] == "operator:action"
        # no longer to run: the route the labels give without `for`
        assert at("002")[0] == without
        assert at("002") == close_out.route(E(kind, labels=lab), None, PENDING)
        # ...down to the rows below the fold: the repo elsewhere
        assert at("002", touched={"Ansible"})[0] in ("card:table", "closed:elsewhere")
        # the slice itself, and a value that names no slice: as without `for`
        assert at("007")[0] == at("none")[0] == without
        # no folder at all: held until triage creates the slice
        assert at("077") == HELD_77
        # without the slices to look at, every `for` folds
        assert R(E(kind, labels={**lab, "for": "051"})) == "wrap-up:fold"
        assert close_out.table_route(E(kind, labels={**lab, "for": "051"}), None,
                                     PENDING) == FOR_PLANNED


def test_a_for_naming_a_slice_its_preparer_seeded_folds_in_both_tables():
    seeded = {**PENDING, 61: ("061", "planning")}
    for kind, lab in (("defect", fix_labels(fix="one-edit", area="plain")),
                      ("improvement", imp_labels())):
        def at(target, lab=lab, kind=kind):
            return close_out.table_route(E(kind, labels={**lab, "for": target}), None,
                                         seeded)
        assert at("061") == ("wrap-up:fold", "the wrap-up — fold into slice 061")
        assert at("61")[0] == at("061_seeded")[0] == "wrap-up:fold"
        assert close_out.route(E(kind, labels={**lab, "for": "061"}), None, seeded) \
            == at("061")
    # through append, in a spec tree: written as the folder writes it, asked a fold
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=())
        folder = slice_dir.parent / "backlog" / "061_seeded"
        folder.mkdir()
        (folder / "plan.md").write_text(SEEDED_PLAN)
        assert close_out.normalise_for({"for": "61"}, slice_dir) == {"for": "061"}
        close_out.init_report(slice_dir)
        code, out, err = run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))
        assert code == 0, err
        code, out, err = run_cli("append", slice_dir, *with_flags(
            IMPROVEMENT, **{"for": "061_seeded"}))
        assert code == 0, err
        assert [entry_of(slice_dir, eid)["labels"]["for"] for eid in ("B1", "I1")] \
            == ["061", "061"]
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "I1") == (
            "wrap-up:fold", "the wrap-up — fold into slice 061")
        assert [(e["id"], a) for e, a in close_out.worklist(slice_dir)] == [
            ("B1", "fold — fold it into slice 061"), ("I1", "fold — fold it into slice 061")]


def test_unlabelled_struck_and_the_wrap_ups_marks():
    assert close_out.route(E("defect")) == ("unlabelled",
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
        assert close_out.route(E("defect", labels=labels, wrap_up=card)) == (
            "card:wrap-up", "card request — the wrap-up asks for a card")
    assert close_out.route(E("defect", labels=fix_labels(), wrap_up=left)) == (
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
CARD_VET = ("vet — a card its author asks for: before the operator reads it, what a "
            "command settles, and its section the card it files (`restate`)")


def test_every_close_is_a_card_request_where_its_author_proposes_a_card():
    assert close_out.route(E(**B1_030)) == CARD_FAULT
    assert close_out.route(E(**B2_030)) == CARD_FAULT
    # the table's own route, so the wrap-up is asked to vet it, not to check it
    assert close_out.table_route(E(**{**B1_030, "wrap_up": None})) == CARD_FAULT
    # without the card proposed, the table closes them as it did
    assert R(E(**{**B1_030, "proposal": None})) == "closed:fault"
    assert R(E(**{**B2_030, "proposal": None})) == "closed:fault"
    card = "card: give it a design"
    for labels, ground in (
            (fix_labels(trigger="future-change"), "it cannot show with the code as it is"),
            (fix_labels(trigger="ordinary-condition", signal="loud"),
             "it is loud on an ordinary condition"),
            (fix_labels(trigger="fault", impact="none", signal="none"), "it has no impact")):
        assert close_out.route(E("defect", labels=labels, proposal=card)) == (
            "card:author", f"{CARD_REQUEST}; the table alone would close it: {ground}")
    elsewhere = fix_labels(trigger="fault", impact="degraded", repo="HelmCharts")
    assert close_out.route(E("defect", labels=elsewhere, proposal=card), {"KubeCoder"}) \
        == ("card:author", f"{CARD_REQUEST}; the table alone would close it: the fix "
                           "lives in HelmCharts, which the slice did not touch")
    unfelt = imp_labels(change="add", size="design", felt="after-incident",
                        prevents="broken")
    assert close_out.route(E("improvement", labels=unfelt, proposal=card)) == (
        "card:author", f"{CARD_REQUEST}; the table alone would close it: it adds "
                       "something for a benefit that is not felt in use")
    # what the table sent to the wrap-up, which looked and left it
    left = {"outcome": "left", "by": "wrap-up", "date": "2026-11-01", "text": ["x"]}
    assert close_out.route(E("defect", labels=fix_labels(), proposal=card,
                             wrap_up=left)) == CARD_LEFT
    assert R(E("defect", labels=fix_labels(trigger="unknown"), proposal=card,
               wrap_up=left)) == "card:author"
    assert R(E("defect", labels=fix_labels(), wrap_up=left)) == "closed:left"
    assert close_out.report_section("card:author") == "Card requests"


def test_what_strikes_or_routes_an_entry_first_wins_over_its_authors_card():
    card = "card: give it a design"
    for reason in ("fixed", "folded into slice 012"):
        struck = {"reason": reason, "by": "wrap-up", "date": "2026-11-01", "commit": None}
        assert close_out.route(E(**{**B2_030, "strike": struck})) == ("record", "the record")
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
    assert close_out.route(E(**{**B2_030, "wrap_up": {**mark, "outcome": "card"}})) == (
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
        assert close_out.route(E("defect", labels=fault, proposal=proposal)) == \
            CARD_FAULT, proposal


def test_slice_030s_card_proposals_come_to_the_operator_as_card_requests():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="030_turn_end_read")
        (slice_dir / "state.json").write_text(json.dumps(
            {"phases": {"1": {"landed": {"root": "/work/PilotApp"}}}}))
        close_out.init_report(slice_dir)
        base = with_flags(DEFECT, trigger="fault", repo="PilotApp", severity="minor")
        for flags in (with_flags(base, impact="broken", proposal=B1_030["proposal"]),
                      with_flags(base, impact="degraded", area="plain",
                                 proposal=B2_030["proposal"]),
                      with_flags(base, impact="degraded", area="plain",
                                 proposal="Close it: it needs a fault.")):
            code, _, err = run_cli("append", slice_dir, *flags)              # B1, B2, B3
            assert code == 0, err
        # the wrap-up vets the two its authors card; it checks no close
        assert {e["id"]: a for e, a in close_out.worklist(slice_dir)} == {
            "B1": CARD_VET, "B2": CARD_VET}
        close_out.leave_entry(slice_dir, "B1", "wrap-up", B1_030["wrap_up"]["text"][0],
                              date="2026-11-01")
        assert [e["id"] for e, _ in close_out.worklist(slice_dir)] == ["B2"]
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "B2") == CARD_FAULT
        assert route_of(slice_dir, "B3")[0] == "closed:fault"
        assert places(slice_dir) == {"Card requests": ["B1", "B2"], "Closed": ["B3"]}
        run_cli("append", slice_dir, *ACTION)                                    # A1
        close_out.render_report(slice_dir)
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
        shown = close_out.show_view(slice_dir, ["B1", "B2"])
        assert shown.count(f"**Route:** {CARD_FAULT[1]}") == 2
        # ruled on, it keeps it, after the ruling
        answer(slice_dir, "B2", answer="Agree", by="pvginkel")
        answer(slice_dir, "A1", answer="Done", by="pvginkel")
        close_out.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        ruled = record[record.index("## Ruled"):record.index("## Asked")]
        assert (f"### B2 — controller: the status line is wrong · minor\n\n**Ruling:** "
                f"answer: Agree · by pvginkel\n\n**Route:** {CARD_FAULT[1]}") in ruled
        assert "### A1 — " in ruled and ruled.count("**Route:**") == 1
        # closed with the report, a card request is not one the table closed
        close_out.close_report(slice_dir, by="pvginkel", date="2026-11-02")
        assert entry_of(slice_dir, "B1")["strike"]["reason"] == \
            "closed with the report, 2026-11-02"
        assert entry_of(slice_dir, "B3")["strike"]["reason"] == \
            "closed with the report, 2026-11-02, as the table routed it: it needs a fault"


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
                      did="carded on Operator Action ANS-276")]
    closed = [_struck("closed with the report, 2026-11-02"),
              _struck("closed by the operator (they carded it themselves)",
                      did="closed by the operator (they carded it themselves)"),
              _struck("closed, P-222 already carrying it", did="closed, P-222 already carrying it"),
              _struck("struck: a duplicate of B1")]
    for want, entries in (("fixed", fixed), ("carded", carded), ("closed", closed)):
        for entry in entries:
            assert close_out.entry_fate(entry) == want, entry
    every = fixed + carded + closed
    assert close_out.fates({"entries": every}) == {
        "entries": 11, "fixed": 3, "carded": 4, "closed": 4}
    # a live entry in a report not closed: no fate is told yet
    assert close_out.fates({"entries": [*every, {"strike": None}]}) is None
    assert close_out.fates({"entries": [], "closed": {"date": "2026-11-02"}}) == {
        "entries": 0, "fixed": 0, "carded": 0, "closed": 0}


def test_closing_the_report_keeps_its_fates_in_the_slices_run_records():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        data = Path(tmp) / "plugin-data"
        folder = run_loop.run_records_dir(slice_dir, data_dir=data)
        folder.mkdir(parents=True)
        (folder / "slice.json").write_text(json.dumps({"slice": slice_dir.name,
                                                       "card": "P-9"}))
        close_out.init_report(slice_dir)
        for headline in ("the status line is wrong", "the log says nothing"):
            close_out.append_entry(slice_dir, "event", headline, "It is.",
                                   provenance="witnessed: the run loop")
        b1 = store(slice_dir)["entries"][0]["id"]
        close_out.strike_entry(slice_dir, b1, "fixed in `abc1234`", by="wrap-up",
                               commit="abc1234", date="2026-11-01")
        was = run_loop.plugin_data_dir
        run_loop.plugin_data_dir = lambda tools_dir=None: data
        try:
            assert close_out.close_report(slice_dir, date="2026-11-02") == (1, [])
        finally:
            run_loop.plugin_data_dir = was
        facts = json.loads((folder / "slice.json").read_text())
        assert facts["card"] == "P-9", "the keys the loops wrote stay"
        assert facts["close_out"] == {"entries": 2, "fixed": 1, "carded": 0, "closed": 1}
        assert facts["updated_at"] and "plugin_version" in facts


def test_touched_repos_are_the_roots_of_the_state():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert close_out.touched_repos(slice_dir) is None
        (slice_dir / "state.json").write_text(json.dumps({"phases": {}}))
        assert close_out.touched_repos(slice_dir) is None
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        # with the spec repo the slice folder sits in (make_slice's `specs`)
        assert close_out.touched_repos(slice_dir) == {"KubeCoder", "KubeCoderSpecs", "specs"}


def test_touched_repos_add_the_repos_the_plans_pending_phases_target():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        state = slice_dir / "state.json"
        # the plan's targets alone: no phase has landed yet
        state.write_text(json.dumps({"phases": {}, "target_roots": [
            "/work/KubeCoderSpecs", "/work/scratch/ElasticsearchDeploy"]}))
        assert close_out.touched_repos(slice_dir) == {
            "KubeCoderSpecs", "ElasticsearchDeploy", "specs"}
        # with the landed roots: the union
        state.write_text(json.dumps({**STATE, "target_roots": [
            "/work/KubeCoder", "/work/scratch/ElasticsearchDeploy"]}))
        assert close_out.touched_repos(slice_dir) == {
            "KubeCoder", "KubeCoderSpecs", "ElasticsearchDeploy", "specs"}
        # an empty list, or junk in it, adds nothing — and names no root alone
        state.write_text(json.dumps({**STATE, "target_roots": []}))
        assert close_out.touched_repos(slice_dir) == {"KubeCoder", "KubeCoderSpecs", "specs"}
        state.write_text(json.dumps({"phases": {}, "target_roots": ["", None, 3]}))
        assert close_out.touched_repos(slice_dir) is None
        state.write_text(json.dumps({"phases": {}, "target_roots": "/work/KubeCoder"}))
        assert close_out.touched_repos(slice_dir) is None


def test_a_repo_a_pending_phase_targets_is_not_elsewhere():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # P1 landed in KubeCoder; P2, still in its rounds, targets a GitHub clone
        (slice_dir / "state.json").write_text(json.dumps({
            "phases": {"1": {"landed": {"root": "/work/KubeCoder"}},
                       "2": {"status": "in_progress"}},
            "target_roots": ["/work/scratch/ElasticsearchDeploy"]}))
        touched = close_out.touched_repos(slice_dir)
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


def test_touched_repos_add_the_spec_repo_the_slice_folder_sits_in():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "PilotAppSpecs" / "slices" / "completed" / "030_x"
        slice_dir.mkdir(parents=True)
        state = slice_dir / "state.json"
        # the doc phase and the wrap-up commit to it, though no phase landed there
        state.write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}},
            "4": {"landed": {"root": "/work/PilotProjects"}}}, "target_roots": []}))
        assert close_out.touched_repos(slice_dir) == {
            "PilotApp", "PilotProjects", "PilotAppSpecs"}
        # it never stands alone: a state that names nothing, or none, is still None
        state.write_text(json.dumps({"phases": {}, "target_roots": []}))
        assert close_out.touched_repos(slice_dir) is None
        state.unlink()
        assert close_out.touched_repos(slice_dir) is None
        # a slice folder without a `slices` ancestor adds none
        bare = Path(tmp) / "PilotAppSpecs" / "030_x"
        bare.mkdir()
        (bare / "state.json").write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}}}}))
        assert close_out.touched_repos(bare) == {"PilotApp"}


def test_what_the_slice_can_push_is_not_where_it_worked():
    """Every phase targets Lib, one of them committed in Deploy beside it, which
    the run cannot push, and App is the primary repo, which has the docs alone.
    A sensitive entry on App is owed before the push and is no fix of the
    wrap-up's; one on Deploy is the other way round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for repo in ("App", "Deploy", "Lib", "Elsewhere"):                 # B1 to B4
            close_out.append_entry(slice_dir, "defect", "h", "b", consequence="c",
                                   labels=fix_labels(area="sensitive", repo=repo))
        state = {"bases": {"/work/App": "main", "/work/Lib": "main",
                           f"{tmp}/specs": "main"},
                 "phases": {"1": {"landed": {"root": "/work/Lib"},
                                  "outside_commits": [
                                      {"repo": "/work/Deploy", "sha": "a1b2c3d"},
                                      {"repo": "", "sha": "a1b2c3d"}, {}, "a1b2c3d", None]},
                            "2": {"outside_commits": None}}}
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert close_out.touched_repos(slice_dir) == {"Lib", "Deploy", "specs"}
        assert close_out.pushed_repos(slice_dir) == {"App", "Lib", "specs"}
        assert set(_owed(slice_dir)) == {"B1", "B3"}
        assert [route_of(slice_dir, eid)[0] for eid in ("B1", "B2", "B3", "B4")] == [
            "card:table", "wrap-up:fix-or-card", "wrap-up:fix-or-card", "card:table"]
        # what is owed can be cleared, and what is not cannot
        _clear(slice_dir, "B1", "push")
        assert set(_owed(slice_dir)) == {"B3"}
        try:
            _clear(slice_dir, "B2", "push")
            raise AssertionError("nothing to clear")
        except ReportError as e:
            assert "a repository the slice can push" in str(e)
        # a run that has begun and landed nothing pushes what it has a base of
        (slice_dir / "state.json").write_text(json.dumps({"bases": state["bases"]}))
        assert close_out.pushed_repos(slice_dir) == {"App", "Lib", "specs"}
        assert close_out.touched_repos(slice_dir) is None


def test_a_repo_label_is_read_by_the_last_part_of_its_path_in_any_case():
    """As a `Target:` line has it, or an absolute path: it was another repository,
    and a sensitive entry on it held nothing."""
    state = {"phases": {"1": {"landed": {"root": "/work/Lib"}}}}
    for written, slices_own in (("../Lib", True), ("/work/Lib/", True), ("lib", True),
                                ("github:acme/LIB", True), ("../MyLib", False),
                                ("Lib/sub", False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            close_out.init_report(slice_dir)
            (slice_dir / "state.json").write_text(json.dumps(state))
            code, _, err = run_cli("append", slice_dir, *with_flags(
                DEFECT, area="sensitive", repo=written))
            assert code == 0, err
            assert bool(_owed(slice_dir)) is slices_own, written
            assert (route_of(slice_dir, "B1")[0] != "card:table") is slices_own, written


def test_a_repo_label_that_names_none_is_owed_as_an_unknown_one_is():
    for label in (None, "none", "unknown", "Unknown", "."):
        labels = {"area": "sensitive", **({} if label is None else {"repo": label})}
        assert close_out._push_reasons({"kind": "defect", "labels": labels}, {"Lib"}) == [
            "its area is sensitive"], label


def test_a_fix_in_the_spec_repo_is_the_wrap_ups_not_a_card_request():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "PilotAppSpecs" / "slices" / "completed" / "030_x"
        slice_dir.mkdir(parents=True)
        (slice_dir / "state.json").write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}}}}))
        touched = close_out.touched_repos(slice_dir)
        prose = fix_labels(fix="one-edit", area=None, repo="PilotAppSpecs")
        assert close_out.route(E("prose", labels=prose), touched) == (
            "wrap-up:fix", "the wrap-up — fix")
        # a repo the slice did not touch is still elsewhere
        assert R(E("prose", labels={**prose, "repo": "HelmCharts"}), touched) == \
            "card:table"


# -- owed before the push ---------------------------------------------------------

def _owed(slice_dir):
    return {e["id"]: reasons for e, reasons in close_out.owed_before_push(slice_dir)}


def test_owed_before_push_lists_a_sensitive_entry_the_push_may_carry():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)

        def add(kind, labels, headline="h"):
            return close_out.append_entry(slice_dir, kind, headline, "b",
                                          consequence="c", labels=labels)

        add("defect", fix_labels(area="sensitive"))                         # B1
        add("defect", fix_labels(area="sensitive", repo="HelmCharts"))      # B2
        add("defect", fix_labels(area="sensitive", repo="unknown"))         # B3
        add("defect", fix_labels(area="sensitive"))                         # B4
        close_out.strike_entry(slice_dir, "B4", "fixed", commit="abc123")
        add("improvement", imp_labels(area="sensitive"))                    # I1
        # how bad it is does not say that the push carries it
        add("defect", fix_labels(impact="severe"))                          # B5
        add("defect", None)                                                 # B6
        add("action", {"trigger": "normal-use", "impact": "severe",
                       "signal": "silent", "area": "sensitive"})            # A1
        add("event", None)                                                  # E1
        # No state.json: every repository is the slice's own.
        why = ["its area is sensitive"]
        assert _owed(slice_dir) == {"A1": why, "B1": why, "B2": why, "B3": why}
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        owed = close_out.owed_before_push(slice_dir)
        # a sensitive entry in a repository the slice never touched is not this
        # push's; an unknown repository may be; report id order
        assert [e["id"] for e, _ in owed] == ["A1", "B1", "B3"]
        assert owed[1][0]["headline"] == "h"


def test_owed_before_push_without_a_store_is_a_report_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        try:
            close_out.owed_before_push(slice_dir)
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)


# -- to fix before Acceptance ------------------------------------------------------

def test_owed_before_test_without_a_store_is_a_report_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="058_secret_rotation")
        try:
            close_out.owed_before_test(slice_dir)
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)


# -- cleared for the push, or for Acceptance ---------------------------------------

def _owing_report(tmp):
    """B1 due before the push, B2 in a sensitive area, B3 due before the test
    and naming V03, A1 a precondition of it, B4 and I1 owed before neither."""
    slice_dir = make_slice(tmp)
    (slice_dir / "verification.json").write_text(json.dumps({"items": [{"id": "V03"}]}))
    close_out.init_report(slice_dir)
    plain = with_flags(DEFECT, area="plain")
    for argv in (with_flags(plain, due="push", severity="major"), DEFECT,
                 with_flags(plain, due="test", headline="V03 asks for less than D2"),
                 with_flags(ACTION, due="test", check="env STAGE_TOKEN",
                            headline="Set the stage's token"),
                 plain, with_flags(IMPROVEMENT, area="sensitive")):
        code, _, err = run_cli("append", slice_dir, *argv)
        assert code == 0, err
    return slice_dir


def _ids(owed):
    return [entry["id"] for entry, _ in owed]


def _clear(slice_dir, eid, before, text="not in what the slice committed", **kw):
    return close_out.add_note(slice_dir, eid, WU, text, clears=before, **kw)


def test_a_clearing_note_takes_an_entry_off_the_list_it_clears_it_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B1", "B2"]
        assert _ids(close_out.owed_before_test(slice_dir)) == ["A1", "B3"]
        # a plain note clears nothing, whatever it says
        code, out, _ = run_cli("note", slice_dir, "B1", "--by", WU, "--text",
                               "the push does not carry it")
        assert (code, out) == (0, "B1 noted\n")
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B1", "B2"]
        code, out, err = run_cli("note", slice_dir, "B1", "--by", WU, "--clears", "push",
                                 "--text", "the push does not carry it\nre-read",
                                 "--date", "2026-12-23")
        assert (code, out) == (0, "B1 noted, cleared for the push\n"), err
        assert entry_of(slice_dir, "B1")["notes"][-1] == {
            "by": WU, "date": "2026-12-23", "clears": "push",
            "text": ["the push does not carry it", "re-read"]}
        assert "clears" not in entry_of(slice_dir, "B1")["notes"][0]
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B2"]
        assert _clear(slice_dir, "A1", "test", "it is set", date="2026-12-23") == \
            f"{WU}, 2026-12-23 — clears it for the test: it is set"
        assert _ids(close_out.owed_before_test(slice_dir)) == ["B3"]
        # the entry is live, and shows the note for what it is
        said = "2026-12-23 — clears it for the push: the push does not carry it\nre-read"
        assert said in run_cli("show", slice_dir, "B1")[1]
        close_out.render_report(slice_dir)
        assert (f"**{WU}, 2026-12-23.** clears it for the push: the push does not carry it"
                in (slice_dir / "close-out-record.md").read_text())


def test_an_unsettling_note_leaves_the_entry_on_the_list_it_names():
    """Of two notes the last counts, and an amendment ends either."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for eid, step, offer in (
                ("B1", "push", "to stop the slice, and offered no phase that fixes it"),
                ("B3", "test", "to go on, for acceptance to fail the criterion")):
            code, out, err = run_cli("note", slice_dir, eid, "--by", WU, "--unsettled", step,
                                     "--text", "a commit holds it", "--date", "2026-12-23")
            assert (code, out) == (0, f"{eid} noted, unsettled for the {step}: the operator "
                                      f"is recommended {offer}\n"), err
        assert entry_of(slice_dir, "B1")["notes"] == [{
            "by": WU, "date": "2026-12-23", "unsettled": "push",
            "text": ["a commit holds it"]}]
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B1", "B2"]
        assert _ids(close_out.owed_before_test(slice_dir)) == ["A1", "B3"]
        said = "2026-12-23 — leaves it unsettled for the push: a commit holds it"
        assert said in run_cli("show", slice_dir, "B1")[1]

        def stands():
            b1 = entry_of(slice_dir, "B1")
            return [bool(of(b1, "push")) for of in (close_out.standing_unsettled,
                                                    close_out.standing_clear)]
        assert stands() == [True, False]
        assert not close_out.standing_unsettled(entry_of(slice_dir, "B1"), "test")
        _clear(slice_dir, "B1", "push")
        assert stands() == [False, True]
        close_out.add_note(slice_dir, "B1", WU, "it does", unsettled="push")
        assert stands() == [True, False]
        code, _, err = run_cli("note", slice_dir, "B1", "--by", WU, "--replaces", "it does",
                               "--text", "read again")
        assert code == 0, err
        assert "unsettled" not in entry_of(slice_dir, "B1")["notes"][-2]
        assert stands() == [False, True]
        close_out.add_note(slice_dir, "B1", WU, "it does", unsettled="push")
        assert _amend(slice_dir, "B1", "--consequence", "a token is published")[0] == 0
        assert stands() == [False, False]


def test_an_unsettling_note_is_refused_as_a_clearing_one_is():
    """And on an action, which is the operator's to do; and beside the other."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        close_out.strike_entry(slice_dir, "B1", "fixed", commit="abc1234")
        before = _files(slice_dir)
        for eid, step, *flag, says in (
                ("B1", "push", "B1 is struck, so it holds nothing up — a note without "
                               "--unsettled"),
                ("B4", "push", "B4 is not owed before the push"),
                ("B2", "test", "write the note without --unsettled"),
                ("A1", "test", "A1 is an action, the operator's to do"),
                ("B2", "push", "--left", "--unsettled is a note of its own"),
                ("B2", "push", "--clears", "push", "a note clears an entry or leaves it "
                                                   "unsettled, never both"),
                ("B2", "merge", "invalid choice")):
            code, out, err = run_cli("note", slice_dir, eid, "--by", WU, "--text", "t",
                                     "--unsettled", step, *flag)
            assert code == 2 and not out and says in err, (eid, err)
        assert _files(slice_dir) == before


def test_an_entry_owed_before_both_is_cleared_for_each_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, due="test"))              # B1
        _clear(slice_dir, "B1", "push")
        assert close_out.owed_before_push(slice_dir) == []
        assert _ids(close_out.owed_before_test(slice_dir)) == ["B1"]


def test_a_clearing_note_is_refused_where_there_is_nothing_to_clear():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))       # B5
        # one cleared already takes another
        _clear(slice_dir, "B2", "push")
        _clear(slice_dir, "B2", "push", "read again: still not")
        close_out.strike_entry(slice_dir, "B1", "fixed", commit="abc1234")
        before = _files(slice_dir)
        note = ("note", slice_dir)
        said = ("--by", WU, "--text", "t")
        for eid, step, says in (
                ("B1", "push", "B1 is struck, so it holds nothing up"),
                ("B4", "push", "B4 is not owed before the push (not due before it, nor a "
                               "fix in a sensitive area"),
                ("I1", "push", "I1 is not owed before the push"),
                ("B5", "push", "B5 is not owed before the push"),
                ("B3", "push", "B3 is not owed before the push"),
                ("B2", "test", "B2 is not owed before the test (not due before it)")):
            code, out, err = run_cli(*note, eid, *said, "--clears", step)
            assert code == 2 and not out and says in err and "without --clears" in err, err
        for flag in (("--left",), ("--replaces", "read again")):
            code, out, err = run_cli(*note, "B2", *said, "--clears", "push", *flag)
            assert code == 2 and not out, (flag, out)
            assert "a note of its own: write it without --left or --replaces" in err, err
            assert "still gets its mark" in err, err
        code, _, err = run_cli(*note, "B2", *said, "--clears", "merge")
        assert code == 2 and "invalid choice" in err, err
        try:
            _clear(slice_dir, "B2", "merge")
            raise AssertionError("only the push and the test are cleared")
        except ReportError as e:
            assert "push or test, not 'merge'" in str(e)
        assert _files(slice_dir) == before


def test_the_operators_words_are_noted_whatever_stands_in_them():
    """The run-slice session writes their answer down as they gave it, and the
    tool refused it over a line number. Another author's text is held to the
    rule as ever."""
    said = "the operator: 'go on, src/app.py:12 is a test address'"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        code, out, err = run_cli("note", slice_dir, "B1", "--by", "run-slice",
                                 "--clears", "push", "--text", said)
        assert (code, out) == (0, "B1 noted, cleared for the push\n"), err
        assert entry_of(slice_dir, "B1")["notes"][-1]["text"] == [said]
        for by in (WU, "code-writer P2 r1"):
            code, _, err = run_cli("note", slice_dir, "B2", "--by", by, "--clears",
                                   "push", "--text", said)
            assert code == 2 and "cites a line by its number" in err, err


def test_a_clearing_note_replaced_is_history_and_clears_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        _clear(slice_dir, "B2", "push", "nothing of it is new")
        code, _, err = run_cli("note", slice_dir, "B2", "--by", WU, "--replaces",
                               "nothing of it", "--text", "the push carries it, beyond my bar",
                               "--date", "2026-12-23")
        assert code == 0, err
        old, new = entry_of(slice_dir, "B2")["notes"]
        assert old["history"] == "note" and "clears" not in old and "clears" not in new
        assert old["text"] == [f"note replaced by {WU}, 2026-12-23 — was: clears it for the "
                               "push: nothing of it is new"]
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B1", "B2"]


def test_a_standing_clear_is_the_last_with_no_amendment_after_it():
    clear = close_out.standing_clear
    one = {"by": WU, "date": "d", "text": ["one"], "clears": "push"}
    two = {**one, "text": ["two"]}
    test = {**one, "clears": "test"}
    amend = {"by": "x", "date": "d", "text": ["amended"], "history": "amend"}
    relabel = {"by": "x", "date": "d", "text": ["r"], "relabel": {"fix": ["a", "b"]}}
    other = {"by": "x", "date": "d", "text": ["o"], "history": "proposal"}
    plain = {"by": "x", "date": "d", "text": ["p"]}
    for notes, stands in (([], None), ([plain], None), ([one], one), ([one, two], two),
                          ([one, plain, relabel, other], one), ([one, test], one),
                          ([one, amend], None), ([one, amend, plain], None),
                          ([one, amend, two], two), ([amend, one], one), ([test], None),
                          ([{**one, "history": "note"}], None)):
        assert clear({"notes": notes}, "push") is stands, notes
    assert clear({}, "push") is None
    assert clear({"notes": [one, test]}, "test") is test


def test_an_amendment_or_a_commit_on_a_file_it_names_puts_a_cleared_entry_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for eid, step in (("B1", "push"), ("B2", "push"), ("B3", "test"), ("A1", "test")):
            _clear(slice_dir, eid, step)
        assert close_out.owed_before_push(slice_dir) == []
        assert close_out.owed_before_test(slice_dir) == []
        for owed, eid, others in ((close_out.owed_before_push, "B2", ["B1", "B2"]),
                                  (close_out.owed_before_test, "A1", ["A1", "B3"])):
            asked = []

            def touched(entry, note, eid=eid, asked=asked):
                asked.append((entry["id"], note["text"]))
                return entry["id"] == eid

            assert _ids(owed(slice_dir, touched)) == [eid]
            assert sorted(asked) == [(i, ["not in what the slice committed"]) for i in others]
        assert _amend(slice_dir, "B1", "--consequence", "a token is published")[0] == 0
        assert close_out.owed_before_push(slice_dir)[0][1] == ["due before the push"]
        assert _ids(close_out.owed_before_push(slice_dir)) == ["B1"]
        # an entry no note clears is owed whatever the caller says of the code
        assert _ids(close_out.owed_before_push(slice_dir, lambda e, n: False)) == ["B1"]


def test_an_entry_names_a_file_by_its_name_or_the_end_of_its_path():
    path = "src/app/foo.py"

    def names(text, path=path, field="headline"):
        return close_out.names_file({field: text}, path, "Repo")

    for text in ("src/app/foo.py", "foo.py", "app/foo.py", "Repo/src/app/foo.py",
                 "/work/Repo/src/app/foo.py", "../Repo/src/app/foo.py", "./src/app/foo.py",
                 "`src/app/foo.py:123`", "foo.py:12-40", "(app/foo.py)", "read in foo.py.",
                 "**foo.py**, twice", "foo.py's lift", "[the lift](src/app/foo.py)",
                 "test it: foo.py::test_x", "Repo:src/app/foo.py", "bar.py and foo.py"):
        assert names(text), text
    for text in ("", "src/app/", "src/app", "the app's foo", "foo", "bar.py", "barfoo.py",
                 "my-foo.py", "other/foo.py", "lib/app/foo.py", "foo.pyi", "foo.py.bak",
                 "foo.py/x", "test_foo.py", ".foo.py", "src/app/foo_py", "Foo.py",
                 "Other/src/app/foo.py", "lib/src/app/foo.py", "MyRepo/src/app/foo.py"):
        assert not names(text), text
    # a file at the root is no other folder's file of that name
    assert names("README.md", "README.md") and names("Repo/README.md", "README.md")
    assert not names("docs/README.md", "README.md")
    # a name with neither an extension nor a capital takes a slash: a word is
    # not a file
    assert names("the Dockerfile copies it", "deploy/Dockerfile")
    assert names("the `Jenkinsfile`", "Jenkinsfile")
    assert not names("the Dockerfile", "deploy/Dockerfile/x")
    assert not names("Jenkinsfile.release", "Jenkinsfile")
    assert not names("the hosts entry", "etc/hosts")
    assert names("etc/hosts", "etc/hosts") and names("Repo/hosts", "hosts")
    assert names("app/hosts", "deploy/app/hosts")
    assert names("see app/[id]/page.tsx", "web/app/[id]/page.tsx")
    assert names("the .gitignore", "web/.gitignore")
    assert not names("anything", "")
    # every field of its author's text, and no note
    for field in ("headline", "consequence", "proposal", "evidence", "author"):
        assert names("read in foo.py", field=field), field
    assert close_out.names_file({"body": ["a", "in foo.py"]}, path, "Repo")
    assert not close_out.names_file({"notes": [{"by": "w", "text": ["foo.py"]}]}, path,
                                    "Repo")


def test_what_the_wrap_up_wrote_names_no_file_of_the_entry():
    """Its restatement and its proposal name what a later fix would touch. A
    proposal is its author's until somebody else gives it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for kw in ({}, {"proposal": "Fix now: `src/a.py`."}):
            run_cli("append", slice_dir, *with_flags(DEFECT, **kw))                # B1, B2

        def names(eid, path):
            return close_out.names_file(entry_of(slice_dir, eid), path, "Repo")
        assert names("B2", "src/a.py") and not names("B1", "src/a.py")
        close_out.restate_entry(slice_dir, "B1", WU, "In `src/a.py`", "And `docs/b.md`.",
                                consequence="`c.md` is stale", provenance="read — `d.md`")
        assert not any(names("B1", path) for path in ("src/a.py", "docs/b.md", "c.md", "d.md"))
        for eid in ("B1", "B2"):
            close_out.propose_entry(slice_dir, eid, WU, "Fix now: `docs/e.md`.")
            assert not names(eid, "docs/e.md"), eid
        # the words it already has, given again, stay their author's
        run_cli("append", slice_dir, *with_flags(DEFECT, proposal="Fix `src/a.py`."))  # B3
        close_out.propose_entry(slice_dir, "B3", WU, "Fix `src/a.py`.")
        assert names("B3", "src/a.py")
        # and one an amendment gives is the entry's
        assert _amend(slice_dir, "B1", "--proposal", "Fix now: `docs/f.md`.")[0] == 0
        assert names("B1", "docs/f.md")


def test_a_report_has_live_entries_until_the_last_is_struck():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        assert close_out.has_live_entries(slice_dir) is False
        # an event the table sends to the record, which waits for nobody
        eid = close_out.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        assert close_out.worklist(slice_dir) == []
        assert close_out.has_live_entries(slice_dir) is True
        close_out.strike_entry(slice_dir, eid, "x")
        assert close_out.has_live_entries(slice_dir) is False


def test_the_work_list_ends_on_what_is_owed_before_the_push_and_the_test():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        items, push, wording, actions = run_cli("worklist", slice_dir)[1].rstrip("\n") \
            .split("\n\n")
        assert items.startswith("6 entries wait for the wrap-up\nB1 · ")
        head, *rows = push.split("\n")
        assert head.startswith("2 entries owed before the push — for each, fix what the push")
        assert "`note --clears push`" in head
        assert rows == ["B1 — controller: the status line is wrong · major "
                        "(due before the push)",
                        "B2 — controller: the status line is wrong (its area is sensitive)"]
        head, *rows = wording.split("\n")
        assert head.startswith("1 entry owed before the test: a criterion worded wrong — ")
        assert "`note --clears test`" in head
        assert rows == ["B3 — V03 asks for less than D2 (V03)"]
        head, *rows = actions.split("\n")
        assert head.startswith("1 entry owed before the test: a precondition, the "
                               "operator's to set up — for each, read whether it holds, "
                               "changing nothing")
        assert "`note --clears test`" in head
        assert rows == ["A1 — Set the stage's token (due before acceptance; check: env "
                        "STAGE_TOKEN)"]
        # a mark takes an entry off the list and not out of its block, a clearing
        # note the other way round
        close_out.leave_entry(slice_dir, "B1", WU, "beyond my bar")
        _clear(slice_dir, "B2", "push")
        out = run_cli("worklist", slice_dir)[1]
        assert "B1 · " not in out and "\nB1 — " in out
        assert "\nB2 · " in out and "B2 — " not in out
        # each block goes with its last row
        _clear(slice_dir, "B1", "push")
        _clear(slice_dir, "A1", "test")
        assert [b.split(" — ")[0] for b in run_cli("worklist", slice_dir)[1].split("\n\n")][1:] \
            == ["1 entry owed before the test: a criterion worded wrong"]


# -- append: the refusals -------------------------------------------------------

def _refused(slice_dir, argv, *needles):
    before = (slice_dir / "close-out.json").read_bytes()
    code, out, err = run_cli("append", slice_dir, *argv)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    assert (slice_dir / "close-out.json").read_bytes() == before
    return err


def test_append_refuses_a_missing_label_naming_every_flag_and_the_kind():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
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


def test_the_cli_refuses_an_authors_line_number_and_the_loops_api_does_not():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        _refused(slice_dir, with_flags(DEFECT, body="it breaks at controller.py:88"),
                 "--body cites a line by its number (`controller.py:88`)",
                 "spec-tree.md § Citing a line")
        _refused(slice_dir, with_flags(DEFECT, consequence="status.go:12 shows it wrong"),
                 "--consequence cites")
        _refused(slice_dir, with_flags(IMPROVEMENT, proposal="Drop helpers.py:3-9 now."),
                 "--proposal cites")
        # a command's output in a fenced block is evidence, not a citation
        code, out, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body="the gate:\n\n```\ntests/t.py:4: AssertionError\n```"))
        assert code == 0, err
        eid = out.strip()
        # a container image's tag is no line
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body="the runtime is mcr.microsoft.com/dotnet/aspnet:9.0 still"))
        assert code == 0, err
        # an amend is checked on what it changes
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--body", "now in x.py:3")
        assert code == 2 and "--body cites" in err, err
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--headline",
                               "controller: wrong")
        assert code == 0, err
        code, _, err = run_cli("amend", slice_dir, eid, "--amended-by", "me", "--note",
                               "see z.py:9", "--headline", "controller: still wrong")
        assert code == 2 and "--note cites" in err, err
        # a passage is read where it lands: evidence in the fence, a citation outside
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--replace",
                               "tests/t.py:4", "tests/t.py:7")
        assert code == 0, err
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--replace",
                               "the gate:", "the gate, in y.py:8:")
        assert code == 2 and "--replace cites" in err and "t.py" not in err, err
        for argv, says in [
            (("note", slice_dir, eid, "--by", "me", "--text", "see w.py:1"), "the note cites"),
            (("note", slice_dir, eid, "--by", "me", "--left", "--text", "w.py:1"),
             "the note cites"),
            (("propose", slice_dir, eid, "--by", "me", "--text", "fix v.py:2"),
             "the proposal cites"),
        ]:
            code, _, err = run_cli(*argv)
            assert code == 2 and says in err, (argv, err)
        # nothing refused left a note: these are the two amends that were taken
        assert [n.get("history") for n in entry_of(slice_dir, eid)["notes"]] == \
            ["amend", "amend"]
        # the loops' API quotes tool output and is not checked
        close_out.add_note(slice_dir, eid, "the run loop", "the gate said x.py:3")
        close_out.append_entry(slice_dir, "event", "the gate failed", "at y.py:9",
                               consequence="none")


def test_the_cli_refuses_an_authors_escaped_or_cut_short_quote_and_the_loops_api_does_not():
    line = '<PackageReference Include="MQTTnet" Version="5.0.1.1416" />'
    escaped = '"' + line.replace('"', '\\"') + '"'
    cut = 'it reads "var now = DateTime.Now.ToString(" first'
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        _refused(slice_dir, with_flags(DEFECT, body=f"Foo.csproj holds {escaped}"),
                 "--body quotes", "with a backslash before a double quote",
                 "spec-tree.md § Citing a line")
        _refused(slice_dir, with_flags(DEFECT, consequence=cut),
                 "--consequence quotes", "ends in an opening parenthesis or quote mark")
        # the same line in a backtick span, as it stands in the file, passes
        code, out, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body=f"Foo.csproj holds `{line}`"))
        assert code == 0, err
        eid = out.strip()
        for argv, says in [
            (("note", slice_dir, eid, "--by", "me", "--text", cut), "the note quotes"),
            (("propose", slice_dir, eid, "--by", "me", "--text", f"set {escaped}"),
             "the proposal quotes"),
        ]:
            code, _, err = run_cli(*argv)
            assert code == 2 and says in err, (argv, err)
        assert entry_of(slice_dir, eid)["notes"] == []
        # the loops' API quotes tool output and is not checked
        close_out.add_note(slice_dir, eid, "the run loop", f"the build said {escaped}")
        close_out.append_entry(slice_dir, "event", "the gate failed", cut,
                               consequence="none")


def test_append_refuses_a_label_of_the_other_family():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        _refused(slice_dir, with_flags(IMPROVEMENT, trigger="fault"),
                 "--trigger: not a label of an improvement")
        _refused(slice_dir, with_flags(DEFECT, benefit="user", felt="in-use"),
                 "--benefit and --felt: not a label of a defect")


def test_append_refuses_an_impact_that_contradicts_the_consequence():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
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
        close_out.init_report(slice_dir)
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
        close_out.init_report(slice_dir)
        _refused(slice_dir, with_flags(IMPROVEMENT, benefit="workflow"),
                 "--benefit workflow", "is not an entry", "Fieldnotes",
                 "`fieldnotes` MCP tool `post`", "category `idea`")


def test_append_refuses_a_for_naming_the_slice_itself_or_one_no_longer_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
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
        close_out.init_report(lone)
        _refused(lone, with_flags(DEFECT, **{"for": "12"}), "no `slices` ancestor")


def plan(folder, how="state"):
    """Make a slice folder planned: a state.json, or a plan.md with a phase."""
    if how == "state":
        (folder / "state.json").write_text(json.dumps({"slice": folder.name}))
    else:
        (folder / "plan.md").write_text("# Plan\n\n## Requirements\n\n### P1 — x\n\n"
                                        "Target: app\n")


def test_slice_stages_carries_each_slice_still_to_run_with_its_stage():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "013_running"))
        root = slice_dir.parent
        (root / "backlog" / "031_in_the_backlog" / "slice.md").write_text("the ask\n")
        plan(root / "013_running")
        for name in ("040_seeded", "041_header_only", "042_odd"):
            (root / "backlog" / name).mkdir()
        plan(root / "backlog" / "040_seeded", how="plan")
        # a header and `###` lines that are no phase heading are no phases: the
        # requirements heading its preparer seeded, and no phase yet
        (root / "backlog" / "041_header_only" / "plan.md").write_text(
            "# Plan\n\n## Requirements\n\n## P1 — not a phase\n### P1 - hyphen\n")
        # a plan.md that cannot be read has no phases
        (root / "backlog" / "042_odd" / "plan.md").mkdir()
        to_run = {n: stage for n, stage in close_out.slice_stages(slice_dir).items()
                  if stage[1] in ("planned", "planning", "unplanned")}
        assert to_run == {
            12: ("012", "unplanned"), 13: ("013", "planned"), 31: ("031", "unplanned"),
            40: ("040", "planned"), 41: ("041", "planning"), 42: ("042", "unplanned")}
        assert close_out.slice_stages(Path(tmp) / "007_x") is None


# A plan.md as the plan-preparer seeds it: the rulings section, and no phase yet.
SEEDED_PLAN = ("# Slice 061 — the seeded one\n\n## Requirements / rulings\n\n"
               "- R1–R3: slice.md's numbered requirements, verbatim, by reference\n\n"
               "## Task shape\n\nOne phase.\n")


def test_a_plan_md_its_preparer_seeded_with_no_phase_is_planning():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=())
        backlog = slice_dir.parent / "backlog"
        plans = {
            "061_seeded": SEEDED_PLAN,
            "062_phased": SEEDED_PLAN + "\n### P1 — the phase\n\nTarget: app\n",
            "063_no_heading": "# Slice 063\n\n## Task shape\n\nOne phase.\n",
            "064_fenced": "# Slice 064\n\n````\n## Requirements / rulings\n```\n````\n",
            "065_run": SEEDED_PLAN,
            "066_after_a_fence": "# Slice 066\n\n```\nx\n```\n\n## Requirements\n",
        }
        for name, text in plans.items():
            (backlog / name).mkdir()
            (backlog / name / "slice.md").write_text("the ask\n")
            (backlog / name / "plan.md").write_text(text)
        plan(backlog / "065_run")
        (backlog / "031_in_the_backlog" / "slice.md").write_text("the ask\n")
        stages = close_out.slice_stages(slice_dir)
        # seeded, no phase: planning; a phase or a state.json wins: planned
        assert stages[61] == ("061", "planning")
        assert stages[66] == ("066", "planning")
        assert (stages[62], stages[65]) == (("062", "planned"), ("065", "planned"))
        # no rulings heading, or one only in a fence, and a slice.md alone: unplanned
        assert stages[63] == ("063", "unplanned")
        assert stages[64] == ("064", "unplanned")
        assert stages[31] == ("031", "unplanned")


def test_append_takes_a_for_naming_a_planned_slice_and_routes_it_to_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        plan(slice_dir.parent / "051_planned")
        close_out.init_report(slice_dir)
        code, out, err = run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "51"}))
        assert code == 0, err
        assert entry_of(slice_dir, out.strip())["labels"]["for"] == "051"
        code, out, err = run_cli("append", slice_dir, *with_flags(
            IMPROVEMENT, **{"for": "051_planned"}))
        assert code == 0, err
        assert places(slice_dir) == {"Comes to you": ["B1", "I1"]}
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "I1") == FOR_PLANNED


def test_append_normalises_label_values_and_names_the_choices():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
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


def test_append_stores_the_entry_in_the_store_shape():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        with clock(T1):
            code, out, _ = run_cli("append", slice_dir, *with_flags(
                DEFECT, body="-", severity="minor",
                consequence="an operator  reads\na wrong status",
                proposal="Card it:\n  the fix  needs a design."),
                                   stdin="\n  first line\n\nsecond paragraph  \n\n")
        assert code == 0 and out.strip() == "B1"
        data = store(slice_dir)
        assert data["store"] == 2 and data["slice"] == "007_argocd_tools_presync_hook"
        assert data["closed"] is None
        assert data["entries"] == [{
            "id": "B1", "kind": "defect", "grade": "minor",
            "headline": "controller: the status line is wrong",
            "body": ["  first line", "", "second paragraph"],
            "consequence": "an operator reads a wrong status",
            "proposal": "Card it: the fix needs a design.",
            "evidence": "witnessed", "author": "code-reviewer, P3 r1", "by": None,
            "created_at": T1,
            "labels": {"trigger": "ordinary-condition", "impact": "broken",
                       "signal": "silent", "fix": "design", "area": "sensitive",
                       "repo": "KubeCoder"},
            "notes": [], "wrap_up": None, "strike": None, "ruling": None}]
        # the proposal stands right after the Consequence
        assert list(data["entries"][0])[5:7] == ["consequence", "proposal"]
        raw = (slice_dir / "close-out.json").read_text()
        assert raw.endswith("}\n") and raw == json.dumps(data, indent=2,
                                                         ensure_ascii=False) + "\n"
        # no temp file left beside it, and nothing rendered on a write
        assert sorted(p.name for p in slice_dir.iterdir()) == ["close-out.json"]
        # without --proposal, a defect stores none
        code, out, _ = run_cli("append", slice_dir, *DEFECT)
        assert entry_of(slice_dir, out.strip())["proposal"] is None
        # the block's fields only where given, after the rest
        code, out, err = run_cli("append", slice_dir, *ACTION, "--check", "env JOB_TOKEN",
                                 "--check", "slice 12 completed", "--due", "Push",
                                 "--option", "Done", "--option", "Not possible", "say why")
        assert code == 0, err
        a1 = entry_of(slice_dir, out.strip())
        assert list(a1)[-4:] == ["ruling", "options", "check", "due"]
        assert a1["options"] == [{"label": "Done"},
                                 {"label": "Not possible", "line": "say why"}]
        assert (a1["check"], a1["due"]) == ("env JOB_TOKEN; slice 12 completed", "push")


def test_an_actions_check_is_the_vocabularys_and_one_before_the_run_needs_one():
    """AIWF-88: an action's check is a fact the tree or the pod shows — never
    a commit, which a push rebases, nor an environment, which may not be the
    one that runs the slice — and an action owed before the run states one,
    or says `manual`."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        run_repo(slice_dir)
        close_out.init_report(slice_dir)
        _refused(slice_dir, [*ACTION, "--check", "the job runs"],
                 "--check: `the job runs` is no check", "`slice <NNN> completed`")
        _refused(slice_dir, [*ACTION, "--check", "origin . main:x contains 45a9ab3"],
                 "45a9ab3, a commit")
        _refused(slice_dir, [*ACTION, "--check", "manual", "--check", "env A"],
                 "`manual` stands alone")
        prerun = with_flags(ACTION, headline="Before /dev:run-slice: restart the pod")
        _refused(slice_dir, prerun, "an action owed before the run needs --check")
        _refused(slice_dir, [*prerun, "--check", "restart pvginkel-pilotapp-addac6"],
                 "an environment")
        code, out, err = run_cli("append", slice_dir, *prerun,
                                 "--check", "env PILOT_TOKEN", "--check",
                                 "origin ../PilotApp main:.kubecoder/config.yaml "
                                 "contains PILOT_TOKEN")
        assert code == 0, err
        assert entry_of(slice_dir, "A1")["check"] == (
            "env PILOT_TOKEN; origin ../PilotApp main:.kubecoder/config.yaml "
            "contains PILOT_TOKEN")
        code, out, err = run_cli("append", slice_dir, *with_flags(
            prerun, headline="Before `/dev:run-slice`: approve the spend"),
            "--check", "manual")
        assert code == 0, err
        # an action after the run may go without one
        assert run_cli("append", slice_dir, *ACTION)[0] == 0
        # the loops' own path takes a pre-run action without one: the run
        # loop reads it as one a person strikes
        close_out.append_entry(slice_dir, "action", "Before /dev:run-slice: x", "b",
                               consequence="c")
        assert [(a["id"], a["check"], a["struck"])
                for a in close_out.prerun_actions(slice_dir)] == [
            ("A1", entry_of(slice_dir, "A1")["check"], False),
            ("A2", "manual", False), ("A4", None, False)]
        close_out.strike_entry(slice_dir, "A2", "approved", by="op")
        assert [a["struck"] for a in close_out.prerun_actions(slice_dir)] == \
            [False, True, False]
    assert close_out.prerun_actions(Path("/nonexistent")) == []



def test_a_check_whose_repo_is_no_directory_is_refused_when_it_is_written():
    """AIWF-324: seven reports of a run stopped on a check that could never
    hold, its sibling written without the `../`."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        app = run_repo(slice_dir).resolve()
        close_out.init_report(slice_dir)
        bare = [*ACTION, "--check", "env A", "--check", "file PilotApp:package.json"]
        _refused(slice_dir, bare, "Error: --check: `file PilotApp:package.json`: "
                 f"{app}/PilotApp is no directory: write a repo beside App as "
                 "`../<Repo>`, here `../PilotApp`, and App itself as `.`")
        # named together with every other refusal
        _refused(slice_dir, [*with_flags(bare, proposal=None), "--check", "the job runs"],
                 "an action needs --proposal", "is no check", "here `../PilotApp`")
        _refused(slice_dir, [*ACTION, "--check", "origin ../Gone main:x contains y"],
                 f"{app.parent}/Gone is no directory")
        assert run_cli("append", slice_dir, *ACTION, "--check",
                       "file ../PilotApp:package.json")[0] == 0                  # A1
        _amend_refused(slice_dir, "A1", ["--check", "file PilotApp:package.json"],
                       "here `../PilotApp`")
        # an amend of another field leaves the entry's own check alone
        (app.parent / "PilotApp").rmdir()
        assert _amend(slice_dir, "A1", "--due", "push")[0] == 0
        assert _amend(slice_dir, "A1", "--check", "")[0] == 0


def test_a_checks_repo_resolves_against_the_run_repo_wherever_the_author_stands():
    was = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        beside = slice_dir.parents[2].resolve()
        try:
            # no repo names the spec repo: the checkout the author stands in
            (beside / "Lone" / "src").mkdir(parents=True)
            os.chdir(beside / "Lone" / "src")
            assert close_out._run_repo(slice_dir) not in (beside / "Lone", beside)
            (beside / "Lone" / ".git").write_text("gitdir: elsewhere\n")
            assert close_out._run_repo(slice_dir) == beside / "Lone"
            # one names it: that one, from the spec repo and from a worktree
            app = run_repo(slice_dir).resolve()
            run_repo(slice_dir, name="Other", spec_repo="../otherspecs")
            (beside / "Broken").mkdir()
            (beside / "Broken" / ".aiworkflowrc").write_text("not toml")
            for stand in (beside / "Lone", slice_dir, app):
                os.chdir(stand)
                assert close_out._run_repo(slice_dir) == app
            # two do: the one the author stands in, else the first
            web = run_repo(slice_dir, name="Web").resolve()
            assert close_out._run_repo(slice_dir) == app
            (web / ".git").mkdir()
            os.chdir(web)
            assert close_out._run_repo(slice_dir) == web
        finally:
            os.chdir(was)


def test_append_asks_a_proposal_of_an_action_a_decision_and_an_improvement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for base, article in ((ACTION, "an action"), (IMPROVEMENT, "an improvement")):
            for missing in (None, " \n "):
                _refused(slice_dir, with_flags(base, proposal=missing),
                         f"Error: {article} needs --proposal: what you would do about "
                         "it and why, in a sentence or two")
        # said with the label refusals, in one error
        err = _refused(slice_dir, with_flags(IMPROVEMENT, proposal=None, felt=None),
                       "missing: --felt", "an improvement needs --proposal")
        assert err.count("Error:") == 1
        # a decision owes its options, two or more, and the one it recommends, and
        # takes no proposal
        bare = with_flags(ACTION, kind="decision", proposal=None)
        _refused(slice_dir, bare, "a decision needs its --option lines, two or more")
        _refused(slice_dir, [*bare, "--option", "Keep", "--recommend", "Keep"],
                 "a decision puts two options or more")
        _refused(slice_dir, [*bare, "--option", "Keep", "--option", "Change"],
                 "a decision needs --recommend")
        _refused(slice_dir, [*bare, "--option", "Keep", "--option", "Change",
                             "--recommend", "Drop"], "--recommend 'Drop' names no --option")
        _refused(slice_dir, [*DECISION, "--proposal", "Keep it."],
                 "a decision takes no --proposal")
        _refused(slice_dir, [*bare, "--option", "Keep", "a", "b"],
                 "--option takes a label and one line")
        # a question in an improvement's headline makes it a decision
        _refused(slice_dir, with_flags(IMPROVEMENT, headline="Drop the duplicate helper?"),
                 "a question in an improvement's headline makes it a decision")
        # the block's fields by kind
        _refused(slice_dir, [*DEFECT, "--check", "x"], "--check is an action's")
        _refused(slice_dir, [*DEFECT, "--recommend", "x"], "--recommend is a decision's")
        _refused(slice_dir, [*IMPROVEMENT, "--option", "a", "--option", "b"],
                 "--option is a decision or an action's")
        code, out, err = run_cli("append", slice_dir, *DECISION)
        assert code == 0 and out.strip() == "D1", err
        # a defect, prose, a test gap and an event owe none, and any kind takes --due
        for argv in (DEFECT, with_flags(DEFECT, kind="prose", area=None),
                     with_flags(DEFECT, kind="test-gap", due="test"),
                     with_flags(ACTION, kind="event", proposal=None, consequence="none",
                                trigger="none", impact="none", signal="none")):
            code, _, err = run_cli("append", slice_dir, *argv)
            assert code == 0, err
        # the loops' path refuses nothing about the proposal
        assert close_out.append_entry(slice_dir, "action", "Do X", "b",
                                      consequence="none") == "A1"
        assert entry_of(slice_dir, "A1")["proposal"] is None
        assert close_out.append_entry(slice_dir, "action", "Do Y", "b", consequence="none",
                                      proposal=" Do it\n now. ", due="push") == "A2"
        assert entry_of(slice_dir, "A2")["proposal"] == "Do it now."
        # ...but a field its kind does not take, it refuses too
        try:
            close_out.append_entry(slice_dir, "defect", "x", "b", check="y")
            raise AssertionError("a defect's check must raise")
        except ReportError as e:
            assert "--check is an action's" in str(e)


def test_provenance_splits_the_evidence_class_off():
    split = close_out._split_provenance
    assert split("witnessed — code-reviewer, P3 r1") == ("witnessed", "code-reviewer, P3 r1")
    assert split("read, plan-reviewer r2") == ("read", "plan-reviewer r2")
    assert split("Read: P2 r1 F3") == ("read", "P2 r1 F3")
    assert split("read-only probe of P2") == (None, "read-only probe of P2")
    assert split("P3 review r1 F3") == (None, "P3 review r1 F3")
    assert split(None) == (None, None)


# -- the loops' path: the labels the tool gives -----------------------------------

def test_the_loops_entries_get_the_tools_labels_and_route_from_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        e1 = close_out.append_entry(slice_dir, "Notable events", "P3 bailed blocked",
                                    "venue off the wire",
                                    consequence="none — the resume took it up",
                                    provenance="witnessed — the driver")
        e2 = close_out.append_entry(slice_dir, "Notable events", "a finding was refuted",
                                    "b", consequence="the operator should check X")
        a1 = close_out.append_entry(slice_dir, "Outstanding actions",
                                    "Push HelmCharts by hand", "b",
                                    consequence="none in this run — the hold stands")
        d1 = close_out.append_entry(slice_dir, "Open questions and rulings", "which?",
                                    "b", consequence="the rollout waits on it")
        b1 = close_out.append_entry(slice_dir, "Bugs", "a bug", "b", consequence="c")
        s1 = close_out.append_entry(slice_dir, "Suggestions", "an idea", "b",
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
        assert close_out.append_entry(slice_dir, "defect", "x", "b", consequence="none",
                                      labels={"impact": "broken"}) == "B2"


def test_append_entry_takes_a_kind_or_one_of_the_five_sections_and_nothing_else():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for bad in ("Summary", "Defects", "bug"):
            try:
                close_out.append_entry(slice_dir, bad, "x", "y")
                raise AssertionError(f"{bad} must raise")
            except ReportError as e:
                assert "unknown kind" in str(e)
        try:
            close_out.append_entry(slice_dir, "Bugs", "x", "y", severity="Blocker")
            raise AssertionError("reviewer severities never reach the report")
        except ReportError:
            pass
        assert store(slice_dir)["entries"] == []


def test_append_without_a_store_or_report_says_run_init():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        try:
            close_out.append_entry(slice_dir, "Bugs", "x", "y")
            raise AssertionError("no store must raise")
        except ReportError as e:
            assert "close_out.py init" in str(e)
        code, _, err = run_cli("list", slice_dir / "close-out.md")
        assert code == 2 and "does not exist" in err and "init" in err


# -- ids ----------------------------------------------------------------------------

def test_ids_are_minted_per_letter_struck_counted_and_never_renamed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        ids = [run_cli("append", slice_dir, *argv)[1].strip() for argv in (
            DEFECT, IMPROVEMENT, DEFECT, with_flags(DEFECT, kind="prose", area=None))]
        assert ids == ["B1", "I1", "B2", "P1"]
        close_out.strike_entry(slice_dir, "B2", "duplicate of B1")
        assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B3"
        code, _, err = run_cli("relabel", slice_dir, "B3", "--by", "wrap-up",
                               "--note", "it is text, not code", "--kind", "prose")
        assert code == 0, err
        e = entry_of(slice_dir, "B3")
        assert e["kind"] == "prose"
        # the next prose is P2, the next defect B4: the id stays B3
        assert run_cli("append", slice_dir, *with_flags(DEFECT, kind="prose",
                                                        area=None))[1].strip() == "P2"
        assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B4"


# -- note, strike ------------------------------------------------------------------

def test_note_adds_a_dated_signed_paragraph_even_to_a_struck_entry():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        para = close_out.add_note(slice_dir, "B1", " consult  1 ",
                                  "  the premise moved:\nP4 rewrote it.\n",
                                  date="2026-08-17")
        assert para == "consult 1, 2026-08-17 — the premise moved:\nP4 rewrote it."
        assert entry_of(slice_dir, "B1")["notes"] == [
            {"by": "consult 1", "date": "2026-08-17",
             "text": ["the premise moved:", "P4 rewrote it."]}]
        close_out.strike_entry(slice_dir, "B1", "fixed")
        code, out, _ = run_cli("note", slice_dir, "B1", "--by", "op", "--text", "-",
                               stdin="still true\n")
        assert code == 0 and out.strip() == "B1 noted"
        assert len(entry_of(slice_dir, "B1")["notes"]) == 2
        for eid, text, date in (("B9", "t", None), ("X", "t", None), ("B1", " \n", None),
                                ("B1", "t", "17-08-2026")):
            try:
                close_out.add_note(slice_dir, eid, "who", text, date=date)
                raise AssertionError(f"{eid}/{text!r}/{date} must raise")
            except ReportError:
                pass
        assert re.fullmatch(r"op, \d{4}-\d{2}-\d{2} — t",
                            close_out.add_note(slice_dir, "B1", "op", "t"))


def test_strike_stores_the_reason_and_commit_and_shows_them_in_the_heading():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="nit"))
        run_cli("append", slice_dir, *DEFECT)
        code, out, _ = run_cli("strike", slice_dir, "B1", "--reason",
                               " resolved by  P4: suite re-run", "--by", "consult 1",
                               "--commit", "19640d9", "--date", "2026-09-30")
        assert code == 0
        assert out.strip() == ("### ~~B1 — controller: the status line is wrong · nit~~ — "
                               "resolved by P4: suite re-run (19640d9); struck by consult 1")
        assert entry_of(slice_dir, "B1")["strike"] == {
            "reason": "resolved by P4: suite re-run", "by": "consult 1",
            "date": "2026-09-30", "commit": "19640d9"}
        # a reason that names the commit already does not repeat it
        heading = close_out.strike_entry(slice_dir, "B2", "resolved by P4 (19640d9)",
                                         commit="19640d9")
        assert heading.endswith("~~ — resolved by P4 (19640d9)")
        # a second strike replaces the first, which stays as a history note
        code, out, err = run_cli("strike", slice_dir, "B1", "--reason", "refuted: P4 was "
                                 "not it", "--by", "consult 2", "--date", "2026-10-01")
        assert code == 0, err
        assert out.strip() == ("### ~~B1 — controller: the status line is wrong · nit~~ — "
                               "refuted: P4 was not it; struck by consult 2")
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] == {"reason": "refuted: P4 was not it", "by": "consult 2",
                                "date": "2026-10-01", "commit": None}
        assert b1["notes"] == [{
            "by": "consult 2", "date": "2026-10-01",
            "text": ["strike replaced — was: resolved by P4: suite re-run (19640d9); "
                     "struck by consult 1"],
            "history": "strike"}]
        # unsigned, the note is the tool's; the same strike again changes nothing
        close_out.strike_entry(slice_dir, "B2", "resolved by P5", date="2026-10-02")
        assert entry_of(slice_dir, "B2")["notes"][-1]["by"] == "strike"
        before = _files(slice_dir)
        code, out, err = run_cli("strike", slice_dir, "B1", "--reason", " refuted:  P4 was "
                                 "not it", "--by", "consult 2", "--date", "2026-10-03")
        assert code == 2 and not out, (out, err)
        assert "strike changes nothing on B1: it is struck so already — refuted: P4 was " \
               "not it; struck by consult 2" in err, err
        assert _files(slice_dir) == before
        code, _, err = run_cli("strike", slice_dir, "B9", "--reason", "x")
        assert code == 2 and "no entry B9" in err


def _committed(root, text):
    """A repository at `root` with one commit: its hash."""
    root.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
    (root / "a").write_text(text)
    for args in (["init", "-q"], ["add", "a"], ["commit", "-qm", text]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    return subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()


def test_a_strike_on_a_commit_no_repository_has_is_refused():
    """It lifts the hold on the push, and named a commit nobody made. One of
    the slice's repositories, of one beside them or of the spec repo counts;
    and with no run on record nothing says where to look."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        work = Path(tmp) / "work"
        shas = [_committed(where, name) for where, name in (
            (work / "App", "the slice's"), (work / "Other", "beside it"),
            (slice_dir, "the spec repo's"))]
        strike = ("strike", slice_dir, "B1", "--reason", "fixed", "--commit")
        (slice_dir / "state.json").write_text(json.dumps(
            {"bases": {str(work / "App"): "main", str(work / "gone"): "main"}}))
        before = _files(slice_dir)
        code, out, err = run_cli(*strike, "deadbee")
        assert code == 2 and not out, out
        assert "--commit deadbee: no commit of App or of a repository beside them" in err
        assert _files(slice_dir) == before
        for commit in (*shas, shas[0][:7], f"App {shas[0]}, {shas[1][:12]}"):
            assert run_cli(*strike, commit)[0] == 0, commit
        # each hash of several is looked up, and a name that is none is no commit
        for commit, said in ((f"{shas[0]}, deadbee", "--commit deadbee: no commit of"),
                             ("App deadbee", "--commit deadbee: no commit of"),
                             ("HEAD~9", "--commit HEAD~9: no commit's hash"),
                             (shas[0][:6], "no commit's hash, of seven characters")):
            code, _, err = run_cli(*strike, commit)
            assert code == 2 and said in err, (commit, err)
        (slice_dir / "state.json").unlink()
        assert run_cli(*strike, "deadbee")[0] == 0


def test_an_entry_whose_strike_does_not_hold_is_put_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for _ in range(3):
            run_cli("append", slice_dir, *DEFECT)                                   # B1-B3
        back = ("unstrike", slice_dir, "B1", "--by", "code-reviewer R2", "--reason",
                "abc1234 changes  another file.", "--date", "2026-12-24")
        code, _, err = run_cli(*back)
        assert code == 2 and "B1 is not struck" in err
        close_out.strike_entry(slice_dir, "B1", "fixed", by="code-writer P2",
                               commit="abc1234")
        assert "B1" not in close_out.live_ids(slice_dir)
        code, out, err = run_cli(*back)
        assert (code, out) == (0, "### B1 — controller: the status line is wrong\n"), err
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] is None and b1["notes"] == [{
            "by": "code-reviewer R2", "date": "2026-12-24", "history": "strike",
            "text": ["strike taken off: abc1234 changes another file — was: fixed "
                     "(abc1234); struck by code-writer P2"]}]
        assert "B1" in close_out.live_ids(slice_dir)
        # what the operator ruled, or the report's close, is no role's to undo
        close_out.strike_entry(slice_dir, "B2", "carded", by=close_out.RULED_BY)
        close_out.strike_entry(slice_dir, "B3", "fixed", by="code-writer P2")
        for eid in ("B2", "B3"):
            if eid == "B3":
                close_out.close_report(slice_dir)
            code, _, err = run_cli("unstrike", slice_dir, eid, "--by", "x", "--reason", "y")
            assert code == 2 and "which stands" in err, (eid, err)


def test_the_operators_answer_to_a_stop_is_taken_back_by_their_session_alone():
    """The session's strike carries out their `done`, and a reviewer's
    `unstrike` took it off."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        close_out.strike_entry(slice_dir, "B1", "done: 'I rotated it'", by="run-slice")
        back = ("unstrike", slice_dir, "B1", "--reason", "it was another's", "--by")
        code, _, err = run_cli(*back, "code-reviewer R2")
        assert code == 2 and "on the operator's word, which stands" in err, err
        assert run_cli(*back, "run-slice")[0] == 0
        assert "B1" in close_out.live_ids(slice_dir)


# -- relabel ---------------------------------------------------------------------

def test_relabel_merges_the_labels_and_leaves_a_note_saying_what_changed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up",
                                 "--note", "the code shows one call site",
                                 "--fix", "one-edit", "--area", "plain",
                                 "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-09-30 — relabelled (fix: design → one-edit, "
                               "area: sensitive → plain): the code shows one call site")
        e = entry_of(slice_dir, "B1")
        assert e["labels"]["fix"] == "one-edit" and e["labels"]["area"] == "plain"
        assert e["labels"]["trigger"] == "ordinary-condition"
        assert e["notes"][-1]["relabel"] == {"fix": ["design", "one-edit"],
                                             "area": ["sensitive", "plain"]}
        # a relabel that changes nothing is refused
        code, _, err = run_cli("relabel", slice_dir, "B1", "--by", "w", "--note", "n",
                               "--fix", "one-edit")
        assert code == 2 and "changes nothing" in err


def test_relabel_applies_the_refusals_but_not_the_consequence_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, consequence="none",
                                                 impact="none", signal="none"))
        run_cli("append", slice_dir, *IMPROVEMENT)
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "n")
        # the Consequence is the author's text: an impact over "none" is taken
        code, _, err = run_cli(*relabel, "--impact", "broken")
        assert code == 0, err
        code, _, err = run_cli(*relabel, "--benefit", "user")
        assert code == 2 and "--benefit: not a label of a defect" in err
        code, _, err = run_cli(*relabel, "--for", "002")
        assert code == 2 and "--for 002: slice 002 is no longer to run" in err
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--benefit", "workflow")
        assert code == 2 and "Fieldnotes" in err
        # moving to the other family drops the old family's labels, and asks
        # for the new one's
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--kind", "defect")
        assert code == 2 and "missing: --trigger, --impact, --signal and --fix" in err
        code, _, err = run_cli("relabel", slice_dir, "I1", "--by", "w", "--note", "n",
                               "--kind", "defect", "--trigger", "fault", "--impact",
                               "degraded", "--signal", "loud", "--fix", "design")
        assert code == 0, err
        e = entry_of(slice_dir, "I1")
        assert e["id"] == "I1" and e["kind"] == "defect"
        assert set(e["labels"]) == {"trigger", "impact", "signal", "fix", "area", "repo"}
        assert e["notes"][-1]["relabel"]["kind"] == ["improvement", "defect"]


def test_relabel_to_a_kind_drops_the_labels_it_does_not_carry_and_names_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up",
                                 "--note", "it is a comment", "--kind", "prose",
                                 "--date", "2026-10-12")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-10-12 — relabelled (kind: defect → prose, "
                               "area: sensitive → —; dropped area, which a prose does "
                               "not carry): it is a comment")
        e = entry_of(slice_dir, "B1")
        assert e["kind"] == "prose" and "area" not in e["labels"]
        assert e["notes"][-1]["relabel"] == {"kind": ["defect", "prose"],
                                             "area": ["sensitive", None]}
        assert "sensitive area" not in close_out.render_report(slice_dir)
        # back to a defect, the area is asked for again
        code, _, err = run_cli("relabel", slice_dir, "B1", "--by", "w", "--note", "n",
                               "--kind", "defect")
        assert code == 2 and "missing: --area" in err


def test_relabel_gives_an_unlabelled_entry_its_first_labels():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        close_out.append_entry(slice_dir, "Bugs", "an old bug", "b", consequence="c")
        base = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "from its text")
        code, _, err = run_cli(*base, "--trigger", "fault")
        assert code == 2 and "missing: --impact, --signal, --fix, --area and --repo" in err
        code, out, err = run_cli(*base, "--trigger", "fault", "--impact", "degraded",
                                 "--signal", "silent", "--fix", "design", "--area",
                                 "plain", "--repo", "KubeCoder")
        assert code == 0, err
        assert "trigger: — → fault" in out
        assert close_out.route(entry_of(slice_dir, "B1"))[0] == "closed:fault"


def test_relabel_dry_run_prints_the_note_and_the_route_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        before = _files(slice_dir)
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "one call site",
                   "--date", "2026-10-13")
        code, out, err = run_cli(*relabel, "--fix", "one-edit", "--area", "plain",
                                 "--dry-run")
        assert code == 0, err
        assert out == ("wrap-up, 2026-10-13 — relabelled (fix: design → one-edit, area: "
                       "sensitive → plain): one call site\n"
                       "route: For the wrap-up — the wrap-up — fix\n")
        assert _files(slice_dir) == before
        # what relabel refuses, the dry run refuses — and writes nothing either
        for flags, needle in ((("--benefit", "user"), "--benefit: not a label of a defect"),
                              (("--fix", "design"), "changes nothing"),
                              (("--for", "002"), "--for 002")):
            code, out, err = run_cli(*relabel, *flags, "--dry-run")
            assert code == 2 and not out and needle in err, (flags, err)
            assert _files(slice_dir) == before
        # the Consequence check stays off, as on relabel: an impact of none over
        # a Consequence that is not none is taken, and closes the entry
        code, out, err = run_cli(*relabel, "--impact", "none", "--signal", "none",
                                 "--dry-run")
        assert code == 0, err
        assert out.endswith("\nroute: Closed — closed — it has no impact\n")
        assert _files(slice_dir) == before
        # the relabel itself leaves the note the dry run printed
        code, real, err = run_cli(*relabel, "--fix", "one-edit", "--area", "plain")
        assert code == 0, err
        assert real == ("wrap-up, 2026-10-13 — relabelled (fix: design → one-edit, area: "
                        "sensitive → plain): one call site\n")
        assert entry_of(slice_dir, "B1")["labels"]["fix"] == "one-edit"


def test_relabel_dry_run_prints_the_route_a_for_naming_a_planned_slice_gives():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        plan(slice_dir.parent / "051_planned")
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        before = _files(slice_dir)
        code, out, err = run_cli("relabel", slice_dir, "B1", "--by", "wrap-up", "--note",
                                 "slice 051 takes it", "--for", "51", "--date",
                                 "2026-10-14", "--dry-run")
        assert code == 0, err
        assert out == ("wrap-up, 2026-10-14 — relabelled (for: — → 051): slice 051 takes it\n"
                       f"route: Comes to you — {FOR_PLANNED[1]}\n")
        assert _files(slice_dir) == before


def test_a_relabel_checks_for_only_where_the_call_gives_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        root = slice_dir.parent
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))
        # 012 runs and is completed; the stored `for` names no slice to run
        (root / "012_later_slice").rename(root / "completed" / "012_later_slice")
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--note", "n")
        code, _, err = run_cli(*relabel, "--impact", "degraded")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "012"
        # a `for` the call gives is checked, the slices that ran refused
        for target, written in (("12", "012"), ("2", "002")):
            code, _, err = run_cli(*relabel, "--for", target)
            assert code == 2 and f"--for {target}: slice {written} is no longer to " \
                "run" in err, err
        # one no folder holds is taken, at the width the folders are written in
        code, _, err = run_cli(*relabel, "--for", "77")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "077"
        code, _, err = run_cli(*relabel, "--for", "31")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "031"


# -- unnote, unstrike: an author takes back what is not committed ------------------

def git(cwd, *args):
    """git with an identity and no signing, whatever the host's config says."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


# -- amend: a live entry corrected, the old text kept ------------------------------

BY = "code-reviewer P3 r1"


# Who amends and why, which every amend says.
AMENDS = ("--amended-by", "consult 1", "--note", "it read wrong")


def _amend(slice_dir, eid, *flags, by=BY, stdin=None):
    return run_cli("amend", slice_dir, eid, *AMENDS,
                   *(("--by", by) if by is not None else ()), *flags, stdin=stdin)


def _amend_refused(slice_dir, eid, flags, *needles, by=BY):
    before = _files(slice_dir)
    code, out, err = _amend(slice_dir, eid, *flags, by=by)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    assert _files(slice_dir) == before
    return err


def test_amend_replaces_each_field_given_and_checks_it_as_append_does():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT, "--by", BY)                           # B1
        code, out, err = _amend(slice_dir, "B1", "--headline",
                                "controller: the  roll's status line is wrong",
                                "--body", "-", "--provenance",
                                "read — code-reviewer, P3 r2", by=" code-reviewer P3  r1",
                                stdin="\n  new first line\n\nsecond  \n\n")
        assert code == 0, err
        assert out == "### B1 — controller: the roll's status line is wrong\n"
        b1 = entry_of(slice_dir, "B1")
        assert b1["headline"] == "controller: the roll's status line is wrong"
        assert b1["body"] == ["  new first line", "", "second"]
        assert (b1["evidence"], b1["author"]) == ("read", "code-reviewer, P3 r2")
        assert (b1["id"], b1["kind"], b1["by"]) == ("B1", "defect", BY)
        assert not (slice_dir / "close-out.md").exists()
        # the rest, the same way: the entry is what an append of it would be
        code, out, err = _amend(slice_dir, "B1", "--consequence", "an  operator misreads",
                                "--proposal", "Card it:\n a design.", "--severity", "NIT")
        assert code == 0, err
        assert out == "### B1 — controller: the roll's status line is wrong · nit\n"
        run_cli("append", slice_dir, *with_flags(
            DEFECT, headline="controller: the roll's status line is wrong",
            body="  new first line\n\nsecond", provenance="read — code-reviewer, P3 r2",
            consequence="an operator misreads", proposal="Card it: a design.",
            severity="nit", by=BY))                                                 # B2
        b1, b2 = entry_of(slice_dir, "B1"), entry_of(slice_dir, "B2")
        assert b1["created_at"] <= b2["created_at"]
        assert [n["history"] for n in b1["notes"]] == ["amend", "amend"]
        assert {**b1, "id": "B2", "created_at": b2["created_at"], "notes": []} == b2
        # a defect owes no proposal: an empty one takes it off
        assert _amend(slice_dir, "B1", "--proposal", "")[0] == 0
        assert entry_of(slice_dir, "B1")["proposal"] is None
        # the Python API is the same call, and anyone amends: --by replaces the author
        assert close_out.amend_entry(slice_dir, "B1", amended_by="w", note="n",
                                     headline="h") == "### B1 — h · nit"
        assert entry_of(slice_dir, "B1")["headline"] == "h"
        assert _amend(slice_dir, "B1", "--severity", "minor", by="wrap-up")[0] == 0
        assert entry_of(slice_dir, "B1")["by"] == "wrap-up"
        # a struck entry is settled: a note adds to it
        close_out.strike_entry(slice_dir, "B1", "fixed")
        _amend_refused(slice_dir, "B1", ["--headline", "x"], "B1 is struck")


def _amend_notes(slice_dir, eid):
    return [n for n in entry_of(slice_dir, eid)["notes"] if n.get("history") == "amend"]


def test_every_amend_leaves_who_why_and_what_stood_there():
    """AIWF-323: whole bodies, options and authors were overwritten, and put back
    by hand."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, body="one\n\n  two"), "--by", BY)
        # neither may be left out
        for drop, flag in ((0, "--amended-by"), (2, "--note")):
            code, _, err = run_cli("amend", slice_dir, "B1", *AMENDS[:drop],
                                   *AMENDS[drop + 2:], "--headline", "x")
            assert code == 2 and f"required: {flag}" in err, err
        for flag, says in (("--amended-by", "amend needs --amended-by"),
                           ("--note", "amend needs a --note")):
            code, _, err = run_cli("amend", slice_dir, "B1", "--headline", "x",
                                   *with_flags(AMENDS, **{flag[2:]: " "}))
            assert code == 2 and says in err, err
        close_out.add_note(slice_dir, "B1", "consult 1", "not owed", date="2026-12-01")
        code, _, err = run_cli(
            "amend", slice_dir, "B1", "--amended-by", " the  wrap-up", "--note", "-",
            "--headline", "controller: the roll is wrong", "--body", "three",
            "--proposal", "Card it.", "--severity", "minor", "--provenance", "read — P4",
            "--date", "2026-12-02", stdin="the log says so\nand the code\n")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        # the author stays the author; the amend stands after the note it came after
        assert b1["by"] == BY and [n.get("history") for n in b1["notes"]] == [None, "amend"]
        assert b1["notes"][1] == {
            "by": "the wrap-up", "date": "2026-12-02", "history": "amend",
            "text": ["amended (headline, body, proposal, provenance, severity): the log "
                     "says so", "and the code",
                     "", "headline — was: controller: the status line is wrong",
                     "", "body — was:", "", "one", "", "  two",
                     "", "proposal — was: —",
                     "", "provenance — was: witnessed — code-reviewer, P3 r1",
                     "", "severity — was: —"]}
        # `show` and the record have it
        for text in (close_out.show_view(slice_dir, ["B1"]),
                     (close_out.render_report(slice_dir),
                      (slice_dir / "close-out-record.md").read_text())[1]):
            assert "body — was:\n\none\n\n  two\n\nproposal — was: —" in text, text
        # --by corrects the author, and says who it was
        assert _amend(slice_dir, "B1", by="code-writer P3")[0] == 0
        assert _amend_notes(slice_dir, "B1")[-1]["text"] == [
            "amended (by): it read wrong", "", f"by — was: {BY}"]
        # one that changes nothing leaves nothing
        _amend_refused(slice_dir, "B1", ["--severity", "minor"], "amend changes nothing",
                       by=None)
        _amend_refused(slice_dir, "B1", [], "amend needs a field to replace", by=None)


def test_amend_keeps_the_option_lines_it_replaces():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DECISION, "--by", BY)                         # D1
        code, _, err = _amend(slice_dir, "D1", "--option", "Keep it", "a yearly bill",
                              "--option", "Drop it", "--recommend", "Drop it")
        assert code == 0, err
        assert _amend_notes(slice_dir, "D1")[0]["text"] == [
            "amended (options, recommend): it read wrong",
            "", "options — was:", "",
            "- **Keep it** (recommended): nothing changes",
            "- **Change it**: costs a release",
            "", "recommend — was: Keep it"]
        # one passage of one option's line: the others are not given again
        code, _, err = _amend(slice_dir, "D1", "--replace", "yearly", "monthly")
        assert code == 0, err
        d1 = entry_of(slice_dir, "D1")
        assert d1["options"] == [{"label": "Keep it", "line": "a monthly bill"},
                                 {"label": "Drop it"}]
        assert d1["recommend"] == "Drop it"
        assert _amend_notes(slice_dir, "D1")[1]["text"] == [
            "amended (options): it read wrong", "",
            "options, a passage — was: yearly", "now: monthly"]
        # a label renamed under the recommendation: checked as append checks it
        _amend_refused(slice_dir, "D1", ["--replace", "Drop it", "Remove it"],
                       "--recommend 'Drop it' names no --option")
        assert _amend(slice_dir, "D1", "--replace", "Drop it", "Remove it",
                      "--recommend", "Remove it")[0] == 0


def test_amend_replace_changes_the_one_passage_and_is_refused_on_none_or_two():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        run_repo(slice_dir)
        close_out.init_report(slice_dir)
        body = "12 of 40 runs failed.\n\n  12 of  41\nwere aaa."
        run_cli("append", slice_dir, *with_flags(
            DEFECT, body=body, consequence="12 runs fail", proposal="Card it: a design."),
            "--by", BY)                                                             # B1
        code, out, err = _amend(slice_dir, "B1", "--replace", "12 of 40", "14 of 40",
                                "--replace", "runs fail", "runs in 40 fail")
        # each pair in a field of its own, and `runs fail` is the body's too
        assert code == 2 and "`runs fail` stands 2 times in B1 (body, consequence): give " \
            "more of the text" in err, err
        assert _amend_notes(slice_dir, "B1") == []
        code, out, err = _amend(slice_dir, "B1", "--replace", "12 of 40", "14 of 40",
                                "--replace", "12 runs", "14 runs")
        assert code == 0 and out.startswith("### B1 — "), err
        b1 = entry_of(slice_dir, "B1")
        assert b1["body"] == ["14 of 40 runs failed.", "", "  12 of  41", "were aaa."]
        assert b1["consequence"] == "14 runs fail"
        assert _amend_notes(slice_dir, "B1")[0]["text"] == [
            "amended (body, consequence): it read wrong",
            "", "body, a passage — was: 12 of 40", "now: 14 of 40",
            "", "consequence, a passage — was: 12 runs", "now: 14 runs"]
        # a passage over a line break, its whitespace as `show` wrapped it; one taken out
        code, _, err = _amend(slice_dir, "B1", "--replace", "of 41 were", "of 41\nare",
                              "--replace", ": a design", "")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        assert b1["body"][2:] == ["  12 of 41", "are aaa."]
        assert b1["proposal"] == "Card it."
        assert _amend_notes(slice_dir, "B1")[1]["text"][2:] == [
            "body, a passage — was: of  41", "were", "now: of 41", "are",
            "", "proposal, a passage — was: : a design", "now: (taken out)"]
        close_out.add_note(slice_dir, "B1", "me", "a word of mine")
        restated(slice_dir, "B1", body="as it is told")
        for pair, says in (
                (("nope", "x"), "`nope` is nowhere in B1's headline, body, consequence, "
                                "proposal, provenance, options or check\n"),
                (("a word of mine", "x"), "written again with `note --replaces`"),
                (("as it is told", "x"), "the restatement is written again with `restate`"),
                (("aa", "b"), "`aa` stands 2 times"),            # overlapping
                ((" ", "x"), "--replace needs OLD"),
                (("aaa", "aaa"), "amend changes nothing on B1"),
                (("14 runs fail", " "), "--consequence needs text")):
            _amend_refused(slice_dir, "B1", ["--replace", *pair], says)
        # a field is given whole or in a passage
        _amend_refused(slice_dir, "B1", ["--replace", "aaa", "b", "--body", "c"],
                       "a passage of the body, which this call also gives whole")
        # what a passage makes of a field is checked as the field is
        _amend_refused(slice_dir, "B1", ["--replace", "Card it.", "x" * 301],
                       "--proposal is")
        run_cli("append", slice_dir, *ACTION, "--check", "file ../PilotApp:x")      # A1
        _amend_refused(slice_dir, "A1", ["--replace", "../PilotApp", "PilotApp"],
                       "here `../PilotApp`")
        assert _amend(slice_dir, "A1", "--replace", "PilotApp:x", "PilotApp:y")[0] == 0
        assert entry_of(slice_dir, "A1")["check"] == "file ../PilotApp:y"
        assert _amend(slice_dir, "B1", "--replace", "witnessed", "read")[0] == 0
        b1 = entry_of(slice_dir, "B1")
        assert (b1["evidence"], b1["author"]) == ("read", "code-reviewer, P3 r1")


def test_a_note_is_replaced_and_its_old_text_stays_as_history():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        note = ("note", slice_dir, "B1", "--by", "code-writer P4")
        close_out.add_note(slice_dir, "B1", "consult 1", "resolved by P3\nre-run green",
                           date="2026-12-01")
        assert _amend(slice_dir, "B1", "--severity", "nit")[0] == 0
        close_out.relabel_entry(slice_dir, "B1", "wrap-up", "one edit after all",
                                labels={"fix": "one-edit"})
        code, out, err = run_cli(*note, "--text", "resolved by P4", "--replaces",
                                 "by P3", "--date", "2026-12-03")
        assert (code, out) == (0, "B1 noted, the note before it kept as history\n"), err
        notes = entry_of(slice_dir, "B1")["notes"]
        # the old one in its place, its writer and date kept; the new one last
        assert [n.get("history") for n in notes] == ["note", "amend", None, None]
        assert notes[0] == {"by": "consult 1", "date": "2026-12-01", "history": "note",
                            "text": ["note replaced by code-writer P4, 2026-12-03 — was: "
                                     "resolved by P3", "re-run green"]}
        assert notes[3] == {"by": "code-writer P4", "date": "2026-12-03",
                            "text": ["resolved by P4"]}
        close_out.add_note(slice_dir, "B1", "me", "resolved twice")
        before = _files(slice_dir)
        for passage, says in (("by P3", "holds `by P3` but the tool's own record"),
                              ("one edit after all", "but the tool's own record"),
                              ("nope", "no note of B1 holds `nope`\n"),
                              ("resolved", "2 notes of B1 hold `resolved`"),
                              (" ", "--replaces needs a passage")):
            code, _, err = run_cli(*note, "--text", "t", "--replaces", passage)
            assert code == 2 and says in err, (passage, err)
        code, _, err = run_cli(*note, "--text", "resolved by P4", "--replaces", "by P4")
        assert code == 2 and "note changes nothing on B1" in err, err
        code, _, err = run_cli(*note, "--text", "t", "--replaces", "x", "--left")
        assert code == 2 and "not allowed with" in err, err
        assert _files(slice_dir) == before


def test_a_note_the_left_out_wrap_up_replaced_comes_back_replaced():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out.add_note(slice_dir, "B1", "consult 1", "resolved by P3")
        close_out.add_note(slice_dir, "B1", "consult 1", "still there")
        before = store(slice_dir)
        close_out.replace_note(slice_dir, "B1", WU, "not resolved", "by P3")
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        assert close_out.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed") \
            == ["B1"]
        notes = entry_of(slice_dir, "B1")["notes"]
        assert notes[:3] == left["entries"][0]["notes"]
        assert [n.get("history") for n in notes] == ["note", None, None, close_out.LANDED]


def test_a_note_of_anothers_is_neither_the_left_out_wrap_ups_nor_brought_back_twice():
    """Written while the wrap-up worked: it stands in the store without the
    wrap-up's writes and in the store as it left it, among them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out.add_note(slice_dir, "B1", "consult 1", "resolved by P3")
        before = store(slice_dir)
        close_out.replace_note(slice_dir, "B1", WU, "not resolved", "by P3")
        close_out.add_note(slice_dir, "B1", "the operator", "seen on dev")
        close_out.add_note(slice_dir, "B1", WU, "it is the page")
        left = store(slice_dir)
        before["entries"][0]["notes"].append(left["entries"][0]["notes"][2])
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out.wrap_up_dropped(slice_dir, ["B1"], left, "it timed out")
        assert close_out.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed") \
            == ["B1"]
        notes = entry_of(slice_dir, "B1")["notes"]
        assert [n.get("history") or n["text"][0] for n in notes] == [
            "note", "seen on dev", close_out.DROPPED, "not resolved", "it is the page",
            close_out.LANDED]
        words = [line for line in notes[2]["text"] if line.startswith("In its words")]
        assert words == ["In its words: not resolved", "In its words: it is the page"]


def test_a_landing_leaves_another_note_where_it_stands():
    """The left-out wrap-up wrote its own note again, and another's stands
    where that one was by now: it is not the note that was replaced. Nor is
    one somebody has written again since themselves."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        close_out.add_note(slice_dir, "B1", WU, "first words")
        close_out.add_note(slice_dir, "B1", "the operator", "seen on dev")
        close_out.replace_note(slice_dir, "B1", WU, "better words", "first")
        left = store(slice_dir)
        before = json.loads(json.dumps(left))
        before["entries"][0]["notes"] = [left["entries"][0]["notes"][1]]
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed")
        assert [n.get("history") or n["text"][0] for n in entry_of(slice_dir, "B1")["notes"]
                ] == ["seen on dev", "note", "better words", close_out.LANDED]

        run_cli("append", slice_dir, *DEFECT)                                       # B2
        close_out.add_note(slice_dir, "B2", "consult 1", "resolved by P3")
        before = store(slice_dir)
        close_out.replace_note(slice_dir, "B2", WU, "not resolved", "by P3")
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out.replace_note(slice_dir, "B2", "the operator", "by hand", "by P3")
        theirs = entry_of(slice_dir, "B2")["notes"]
        close_out.restore_wrap_up_writes(slice_dir, before, left, {}, "it landed")
        assert entry_of(slice_dir, "B2")["notes"][:2] == theirs


def test_amend_runs_appends_checks_on_the_entry_as_it_would_be():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT, "--by", BY)                           # B1
        assert _amend(slice_dir, "B1", "--impact", "degraded")[0] == 0
        # the Consequence against the impact, either way round — which relabel skips
        _amend_refused(slice_dir, "B1", ["--consequence", "none"],
                       "--impact degraded over a --consequence that opens with none")
        _amend_refused(slice_dir, "B1", ["--impact", "none", "--signal", "none"],
                       "--impact none over a --consequence that is not none")
        _amend_refused(slice_dir, "B1", ["--signal", "none"],
                       "--signal none with --impact degraded")
        code, _, err = _amend(slice_dir, "B1", "--consequence", "none", "--impact", "none",
                              "--signal", "none")
        assert code == 0, err
        _amend_refused(slice_dir, "B1", ["--signal", "loud"], "--signal loud with --impact none")
        # a field append requires is not emptied
        for flag in ("--headline", "--body", "--consequence"):
            _amend_refused(slice_dir, "B1", [flag, " \n "], f"{flag} needs text")
        # a label of the other family, and a for naming no slice still to run
        _amend_refused(slice_dir, "B1", ["--benefit", "user"],
                       "--benefit: not a label of a defect")
        _amend_refused(slice_dir, "B1", ["--for", "002"],
                       "--for 002: slice 002 is no longer to run")
        run_cli("append", slice_dir, *IMPROVEMENT, "--by", BY)                      # I1
        _amend_refused(slice_dir, "I1", ["--trigger", "fault"],
                       "--trigger: not a label of an improvement")
        # an action and an improvement keep their proposal, a decision its options
        run_cli("append", slice_dir, *ACTION, "--by", BY)                           # A1
        run_cli("append", slice_dir, *DECISION, "--by", BY)                         # D1
        for eid, article in (("A1", "an action"), ("I1", "an improvement")):
            for empty in ("", " \n "):
                _amend_refused(slice_dir, eid, ["--proposal", empty],
                               f"Error: {article} needs --proposal: what you would do "
                               "about it and why, in a sentence or two")
        _amend_refused(slice_dir, "D1", ["--option", "Only one"],
                       "a decision puts two options or more")
        _amend_refused(slice_dir, "D1", ["--recommend", "Drop"], "names no --option")
        _amend_refused(slice_dir, "D1", ["--proposal", "Keep."],
                       "a decision takes no --proposal")
        assert _amend(slice_dir, "D1", "--option", "A", "--option", "B", "--recommend",
                      "B")[0] == 0
        assert entry_of(slice_dir, "D1")["options"] == [{"label": "A"}, {"label": "B"}]
        _amend_refused(slice_dir, "A1", ["--due", "never"], "invalid choice")
        assert _amend(slice_dir, "A1", "--due", "test", "--check", "manual")[0] == 0
        assert (entry_of(slice_dir, "A1")["due"], entry_of(slice_dir, "A1")["check"]) == \
            ("test", "manual")
        assert _amend(slice_dir, "A1", "--check", "")[0] == 0
        assert "check" not in entry_of(slice_dir, "A1")
        # every refusal in one error
        err = _amend_refused(slice_dir, "A1", ["--proposal", "", "--benefit", "user"],
                             "--benefit: not a label", "an action needs --proposal")
        assert err.count("Error:") == 1


def test_amend_merges_the_labels_over_the_entrys_and_for_none_clears_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}), "--by", BY)
        code, _, err = _amend(slice_dir, "B1", "--fix", "one-edit", "--area", "Plain")
        assert code == 0, err
        b1 = entry_of(slice_dir, "B1")
        assert b1["labels"] == {"trigger": "ordinary-condition", "impact": "broken",
                                "signal": "silent", "fix": "one-edit", "area": "plain",
                                "repo": "KubeCoder", "for": "012"}
        assert list(b1["labels"]) == [k for k in close_out.LABELS if k in b1["labels"]]
        assert b1["notes"][0]["text"] == [
            "amended (labels): it read wrong", "",
            "labels — fix: design → one-edit, area: sensitive → plain"]
        assert _amend(slice_dir, "B1", "--for", "none")[0] == 0
        assert "for" not in entry_of(slice_dir, "B1")["labels"]
        _amend_refused(slice_dir, "B1", ["--for", "NONE"], "amend changes nothing on B1")
        # a given for is written as the folder's number
        assert _amend(slice_dir, "B1", "--for", "31")[0] == 0
        assert entry_of(slice_dir, "B1")["labels"]["for"] == "031"
        # the CLI documents the clearing value
        _, subs = close_out.build_parser()
        assert "--for none clears it" in " ".join(subs["amend"].format_help().split())


# -- the wrap-up: marks and worklist ---------------------------------------------

def test_a_card_request_and_leave_mark_the_entry_and_the_card_is_its_proposal():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                  # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, fix="one-edit",
                                                 area="plain"))                 # B2
        close_out.propose_entry(slice_dir, "B1", "code-reviewer, P3 r1",
                                "Close it: it needs a fault.", date="2026-09-30")
        # a card request is the section Agree files: the entry restated first
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", "wrap-up", "--card",
                               "--text", "Card it.")
        assert code == 2 and "B1 is not restated" in err and "`restate` it first" in err
        restated(slice_dir, "B1")
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", "wrap-up", "--card",
                                 "--text", "reached on every restart;\nneeds a design",
                                 "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == "**Proposal:** reached on every restart; needs a design"
        b1 = entry_of(slice_dir, "B1")
        assert b1["wrap_up"] == {
            "outcome": "card", "by": "wrap-up", "date": "2026-09-30",
            "text": ["reached on every restart;", "needs a design"]}
        # the card request is the entry's proposal; the one it replaced is a note
        assert b1["proposal"] == "reached on every restart; needs a design"
        assert b1["notes"] == [{"by": "wrap-up", "date": "2026-09-30",
                                "text": ["proposal replaced — was: Close it: it needs a "
                                         "fault."], "history": "proposal"}]
        code, out, err = run_cli("note", slice_dir, "B2", "--by", "wrap-up", "--left",
                                 "--text", "the path is dead code", "--date", "2026-09-30")
        assert code == 0, err
        assert out.strip() == "wrap-up, 2026-09-30 — looked and left it: the path is dead code"
        assert entry_of(slice_dir, "B2")["proposal"] is None
        assert entry_of(slice_dir, "B2")["notes"] == []
        assert route_of(slice_dir, "B1") == ("card:wrap-up",
                                             "card request — the wrap-up asks for a card")
        assert route_of(slice_dir, "B2") == ("closed:left",
                                             "closed — the wrap-up looked and left it")
        assert places(slice_dir) == {"Card requests": ["B1"], "Closed": ["B2"]}
        # a card request's mark is `propose --card`: a left mark would replace it and
        # close the entry, so it is refused and the store is unchanged
        code, _, err = run_cli("note", slice_dir, "B1", "--by", "wrap-up", "--left",
                               "--text", "not likely")
        assert code == 2 and "B1 is a card request" in err and "`propose --card`" in err
        assert entry_of(slice_dir, "B1")["wrap_up"] == b1["wrap_up"]
        assert entry_of(slice_dir, "B1")["notes"] == b1["notes"]
        # a second mark replaces the first, which stays as a history note
        restated(slice_dir, "B2")
        close_out.propose_entry(slice_dir, "B2", "wrap-up", "the path is live after all",
                                date="2026-10-01", mark="card")
        b2 = entry_of(slice_dir, "B2")
        assert b2["wrap_up"]["outcome"] == "card"
        assert b2["notes"][-1] == {"by": "wrap-up", "date": "2026-09-30",
                                   "text": ["looked and left it: the path is dead code"],
                                   "history": "wrap-up"}
        # the marks are among the notes of the full view
        shown = close_out.show_view(slice_dir, ["B1", "B2"])
        assert "wrap-up, 2026-10-01 — asks for a card: the path is live after all" in shown
        assert "wrap-up, 2026-09-30 — looked and left it: the path is dead code" in shown
        # a struck entry takes no mark
        close_out.strike_entry(slice_dir, "B2", "gone")
        code, _, err = run_cli("note", slice_dir, "B2", "--by", "w", "--left", "--text", "t")
        assert code == 2 and "struck" in err
        code, _, err = run_cli("propose", slice_dir, "B2", "--by", "w", "--card",
                               "--text", "t")
        assert code == 2 and "struck" in err


def test_propose_sets_the_proposal_and_keeps_the_one_it_replaces():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                   # B1
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", "code-reviewer",
                                 "--text", "-", "--date", "2026-10-02",
                                 stdin="Card it:\n  the fix needs a design.\n")
        assert code == 0, err
        assert out.strip() == "**Proposal:** Card it: the fix needs a design."
        b1 = entry_of(slice_dir, "B1")
        assert b1["proposal"] == "Card it: the fix needs a design." and b1["notes"] == []
        line = close_out.propose_entry(slice_dir, "B1", " wrap-up ", "Fix now: one edit.",
                                       date="2026-10-02")
        assert line == "**Proposal:** Fix now: one edit."
        b1 = entry_of(slice_dir, "B1")
        assert b1["proposal"] == "Fix now: one edit."
        assert b1["notes"] == [{"by": "wrap-up", "date": "2026-10-02",
                                "text": ["proposal replaced — was: Card it: the fix needs "
                                         "a design."], "history": "proposal"}]
        # the same proposal again replaces nothing
        close_out.propose_entry(slice_dir, "B1", "wrap-up", "Fix now:  one edit.")
        assert len(entry_of(slice_dir, "B1")["notes"]) == 1
        for eid, by, text, needle in (("B1", "w", " ", "a proposal needs --text"),
                                      ("B1", " ", "t", "a proposal needs --by"),
                                      ("B9", "w", "t", "no entry B9")):
            code, _, err = run_cli("propose", slice_dir, eid, "--by", by, "--text", text)
            assert code == 2 and needle in err, err
        close_out.strike_entry(slice_dir, "B1", "fixed")
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", "w", "--text", "t")
        assert code == 2 and "B1 is struck — a struck entry is settled" in err
        assert entry_of(slice_dir, "B1")["proposal"] == "Fix now: one edit."


def test_a_store_written_before_the_proposal_reads_as_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)
        data = store(slice_dir)
        del data["entries"][0]["proposal"]
        (slice_dir / "close-out.json").write_text(json.dumps(data))
        close_out.render_report(slice_dir)
        assert "```action id=A1" in report(slice_dir)
        assert "**Proposal:**" not in report(slice_dir)
        assert "**Proposal:**" not in close_out.show_view(slice_dir, ["A1"])
        assert close_out.entry_counts(slice_dir)[close_out.NO_PROPOSAL] == 1
        close_out.propose_entry(slice_dir, "A1", "the operator", "Do it.")
        assert entry_of(slice_dir, "A1")["proposal"] == "Do it."
        assert entry_of(slice_dir, "A1")["notes"] == []


WU = "wrap-up"


def restated(slice_dir, eid, headline="the ask, as the wrap-up puts it",
             body="the story as it stands", date="2026-09-30"):
    """The restatement a card or a word request takes before its proposal."""
    return close_out.restate_entry(slice_dir, eid, WU, headline, body, date=date)
EASY = with_flags(DEFECT, fix="one-edit", area="plain")     # the wrap-up's, to fix
WORD = ("design/engine-and-sync.md, the line \"The engine syncs on demand.\" — say it syncs "
        "on start; a design record is corrected on the operator's word (CLAUDE.md § Design "
        "records)")
WORD_ROUTE = ("operator:word", "to you — the wrap-up asks for your word on its edit")


def test_a_word_request_brings_the_entry_to_the_operator_whatever_the_table_said():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *EASY)                                      # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))       # B2
        assert route_of(slice_dir, "B1")[0] == "wrap-up:fix"
        assert route_of(slice_dir, "B2")[0].startswith("closed:")
        restated(slice_dir, "B1")
        restated(slice_dir, "B2")
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--word", "--text",
                                 "-", "--date", "2026-10-24", stdin=WORD + "\n")
        assert code == 0, err
        assert out == f"**Proposal:** {WORD}\n"
        close_out.propose_entry(slice_dir, "B2", WU, WORD, date="2026-10-24", mark="word")
        b1 = entry_of(slice_dir, "B1")
        assert b1["wrap_up"] == {"outcome": "word", "by": WU, "date": "2026-10-24",
                                 "text": [WORD]}
        # its words are the proposal the operator's assent executes
        assert b1["proposal"] == WORD and "proposed" not in b1
        for eid in ("B1", "B2"):
            assert route_of(slice_dir, eid) == WORD_ROUTE
        assert places(slice_dir) == {"Comes to you": ["B1", "B2"]}
        counts = close_out.entry_counts(slice_dir)
        assert (counts["to you"], counts["wrap-up"], counts["closed"],
                counts[close_out.NO_PROPOSAL]) == (2, 0, 0, 0)
        assert close_out.counts_line(counts).startswith(
            "to you 2 · card requests 0 · wrap-up 0 · unlabelled 0 · closed 0")
        # a marked entry waits for nothing
        assert close_out.worklist(slice_dir) == []
        assert f"**Route:** {WORD_ROUTE[1]}" in close_out.show_view(slice_dir, ["B1"])
        # the document asks for the word as the proposal of a decision
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        assert doc.count(f"```decision id=B1\nproposal: {asks_document.scalar(WORD)}\n```") \
            == 1
        assert close_out.verb_usage("propose").splitlines()[0] == (
            "close_out.py propose <close-out.md> <id> --by BY --text TEXT [--card | --word] "
            "[--date DATE]")


def test_restate_gives_the_section_and_the_record_keeps_the_authors_text():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor",
                                                 trigger="normal-use"))       # B1
        close_out.add_note(slice_dir, "B1", "consult 1", "not owed as a phase",
                           date="2026-10-31")
        restate = ("restate", slice_dir, "B1", "--by", WU, "--date", "2026-10-31")
        code, out, err = run_cli(
            *restate, "--headline", "Card it: the status line is wrong after every restart",
            "--body", "-", "--consequence", "every operator reads a wrong status",
            "--provenance", "witnessed — wrap-up, on abc1234",
            stdin="How it is reached:\n\n- a restart\n- any reload\n")
        assert code == 0, err
        assert out == "## Card it: the status line is wrong after every restart\n"
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"] == {
            "by": WU, "date": "2026-10-31",
            "headline": "Card it: the status line is wrong after every restart",
            "body": ["How it is reached:", "", "- a restart", "- any reload"],
            "consequence": "every operator reads a wrong status",
            "evidence": "witnessed", "author": "wrap-up, on abc1234"}
        # the author's own text is untouched
        assert b1["headline"] == "controller: the status line is wrong"
        assert b1["body"] == ["the body"] and b1["notes"][0]["by"] == "consult 1"
        code, out, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--card", "--text",
                                 "Card it in KubeCoder, as the section says.",
                                 "--date", "2026-10-31")
        assert code == 0, err
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        # the section is the restatement, told once: no note, no author's text
        assert ("## Card it: the status line is wrong after every restart\n\n"
                "How it is reached:\n\n- a restart\n- any reload\n\n"
                "**Consequence:** every operator reads a wrong status\n\n"
                "**Provenance:** witnessed — wrap-up, on abc1234\n\n"
                "```decision id=B1\nproposal: Card it in KubeCoder, as the section says.\n"
                "```") in doc
        for gone in ("the body", "not owed as a phase", "controller: the status line"):
            assert gone not in doc, gone
        # the record keeps the trail under the heading the document asked it by
        record = (slice_dir / "close-out-record.md").read_text()
        assert ("### B1 — Card it: the status line is wrong after every restart · minor\n\n"
                "**As its author wrote it:** controller: the status line is wrong\n\n"
                "the body\n\n**Consequence:** an operator reads a wrong status\n\n"
                "**Provenance:** witnessed — code-reviewer, P3 r1\n\n"
                "**consult 1, 2026-10-31.** not owed as a phase\n\n"
                "**wrap-up, 2026-10-31.** asks for a card: Card it in KubeCoder, as the "
                "section says.") in record
        # the card an agreed card request files: the section's heading, then its body
        code, out, err = run_cli("show", slice_dir, "B1", "--card")
        assert code == 0, err
        assert out == ("Card it: the status line is wrong after every restart\n\n"
                       "How it is reached:\n\n- a restart\n- any reload\n\n"
                       "**Consequence:** every operator reads a wrong status\n\n"
                       "**Provenance:** witnessed — wrap-up, on abc1234\n")
        code, _, err = run_cli("show", slice_dir, "--card")
        assert code == 2 and "names the entries" in err
        # the full view shows both, the restatement first
        shown = close_out.show_view(slice_dir, ["B1"])
        assert shown.startswith(
            "### B1 — controller: the status line is wrong · minor\n\n"
            "**Restated** (wrap-up, 2026-10-31): Card it: the status line is wrong after "
            "every restart\n\nHow it is reached:")
        assert "**As its author wrote it:**\n\nthe body\n\n" in shown
        # a second restatement replaces the first, kept as history; the same again
        # adds nothing
        close_out.restate_entry(slice_dir, "B1", WU, "Card it: the status line",
                                "the new story", date="2026-11-01")
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"]["headline"] == "Card it: the status line"
        assert b1["restated"]["consequence"] == "every operator reads a wrong status"
        assert b1["notes"][-1] == {
            "by": WU, "date": "2026-11-01",
            "text": ["restatement replaced — was: Card it: the status line is wrong after "
                     "every restart", "", "How it is reached:", "", "- a restart",
                     "- any reload"], "history": "restated"}
        close_out.restate_entry(slice_dir, "B1", WU, "Card it: the status line",
                                "the new story", date="2026-11-02")
        assert len(entry_of(slice_dir, "B1")["notes"]) == len(b1["notes"])
        # the consequence and the provenance it does not give are the first
        # restatement's, kept
        close_out.render_report(slice_dir)
        assert ("the new story\n\n**Consequence:** every operator reads a wrong status\n\n"
                "**Provenance:** witnessed — wrap-up, on abc1234") in report(slice_dir)
        # refused: no headline, no body, a line cited by its number, a struck entry
        for argv, says in [
            (("--headline", " ", "--body", "b"), "needs --headline"),
            (("--headline", "h", "--body", " "), "needs --body"),
            (("--headline", "h", "--body", "see close_out.py:12"), "cites a line"),
            (("--headline", "h", "--body", "b", "--by", " "), "needs --by"),
        ]:
            code, _, err = run_cli(*restate, *argv)
            assert code == 2 and says in err, (argv, err)
        close_out.strike_entry(slice_dir, "B1", "gone")
        code, _, err = run_cli(*restate, "--headline", "h", "--body", "b")
        assert code == 2 and "B1 is struck" in err


def test_a_second_restate_keeps_the_first_ones_consequence_and_provenance():
    """KubeCoder slice 254's T1: a shorter second restate, forced by the
    word limit, brought back a Consequence and a Provenance the facts had
    already disproved. A restate that leaves either out keeps the
    restatement before's, and says which it kept; with none before, the
    section's lines are the author's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *DEFECT)                                    # B2

        def restate(eid, *argv):
            return run_cli("restate", slice_dir, eid, "--by", WU, "--headline", "Card it",
                           "--date", "2026-11-15", *argv)

        code, out, err = restate("B1", "--body", "the first story",
                                 "--consequence", "nobody reads a wrong status: fixed since",
                                 "--provenance", "read — wrap-up, on abc1234")
        assert (code, out) == (0, "## Card it\n"), err
        code, out, err = restate("B1", "--body", "shorter")
        assert code == 0, err
        assert out.splitlines()[:2] == [
            "## Card it",
            "kept the previous restatement's Consequence and Provenance, which this call "
            "leaves out; give --consequence or --provenance to replace them"]
        b1 = entry_of(slice_dir, "B1")
        assert b1["restated"] == {
            "by": WU, "date": "2026-11-15", "headline": "Card it", "body": ["shorter"],
            "consequence": "nobody reads a wrong status: fixed since",
            "evidence": "read", "author": "wrap-up, on abc1234"}
        assert b1["notes"][-1]["text"] == [
            "restatement replaced — was: Card it", "", "the first story"]
        assert close_out.card_view(slice_dir, ["B1"]) == (
            "Card it\n\nshorter\n\n**Consequence:** nobody reads a wrong status: fixed "
            "since\n\n**Provenance:** read — wrap-up, on abc1234")
        # one given, the other kept
        code, out, err = restate("B1", "--body", "shorter", "--consequence", "a wrong status")
        assert code == 0, err
        assert out.splitlines()[1] == (
            "kept the previous restatement's Provenance, which this call leaves out; give "
            "--provenance to replace it")
        b1 = entry_of(slice_dir, "B1")["restated"]
        assert (b1["consequence"], b1["evidence"], b1["author"]) == (
            "a wrong status", "read", "wrap-up, on abc1234")
        # both given: nothing kept
        code, out, err = restate("B1", "--body", "shorter", "--consequence", "a wrong status",
                                 "--provenance", "witnessed — wrap-up, on def5678")
        assert code == 0 and "kept" not in out, err
        assert entry_of(slice_dir, "B1")["restated"]["author"] == "wrap-up, on def5678"
        # a first restatement keeps nothing: the section's lines are the author's
        code, out, err = restate("B2", "--body", "the story")
        assert code == 0 and "kept" not in out, err
        assert "consequence" not in entry_of(slice_dir, "B2")["restated"]
        assert close_out.card_view(slice_dir, ["B2"]) == (
            "Card it\n\nthe story\n\n**Consequence:** an operator reads a wrong status\n\n"
            "**Provenance:** witnessed — code-reviewer, P3 r1")


def test_a_proposal_is_one_line_of_at_most_the_bound():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        long = "Card it: " + "x" * asks_checks.PROPOSAL_MAX
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=long))
        assert code == 2 and "a proposal is a line of at most 300" in err, err
        assert store(slice_dir)["entries"] == []
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        code, _, err = run_cli("amend", slice_dir, "B1", *AMENDS, "--proposal", long)
        assert code == 2 and "--proposal is" in err, err
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text", long)
        assert code == 2 and "the proposal is" in err, err
        assert entry_of(slice_dir, "B1")["proposal"] is None
        # a proposal over several lines is collapsed into one, then bounded
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text",
                               "Card it:\n  it needs a design.")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["proposal"] == "Card it: it needs a design."
        # the functions the loops call are not bounded
        close_out.propose_entry(slice_dir, "B1", "the run loop", long)
        assert entry_of(slice_dir, "B1")["proposal"] == long


# -- a proposal never reaches a phase still to run ---------------------------------

RUNNING_PLAN = ("# Plan\n\n## Requirements\n\n"
                "### P2 — lift the cache ✅ DONE\n\nTarget: app\n\n"
                "### P3 — the controller\n\nTarget: app\n\n"
                "### P4 — the lift\n\nTarget: app\n\n"
                "### P5 — the docs\n\nTarget: app\n")
TO_P4 = "fix now in P4, which edits the lift anyway"


def running(slice_dir, phases=None, state=True):
    """A slice mid-run: P2 merged and stamped, P3 under review, P4 and P5
    still to come — absent from state.json unless `phases` says otherwise.
    Without `state`, the plan loop's folder: plan.md and no state.json."""
    (slice_dir / "plan.md").write_text(RUNNING_PLAN)
    if state:
        (slice_dir / "state.json").write_text(json.dumps({
            "slice": slice_dir.name,
            "phases": phases or {"2": {"status": "merged"},
                                 "3": {"status": "in_progress"}}}))
    close_out.init_report(slice_dir)


def unrun(what, p):
    return (f"{what} names {p}, a phase of this run that has not run yet, and a proposal "
            f"never reaches a phase: write the fix you want from {p} into {p}'s section "
            f"of plan.md, in place, where its writer reads it, and give the entry a "
            f"proposal that leaves {p} out")


def test_append_refuses_a_proposal_naming_a_phase_of_the_run_still_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        # P4 not yet in state.json: the run loop creates it when it gets there
        err = _refused(slice_dir, with_flags(DEFECT, proposal=TO_P4), unrun("--proposal", "P4"))
        assert "P5" not in err and "P3" not in err
        # one line per phase named, reported with the other refusals
        err = _refused(slice_dir, with_flags(DEFECT, proposal="fix in P5 or in P4",
                                             trigger=None),
                       "--trigger", unrun("--proposal", "P5"), unrun("--proposal", "P4"))
        assert err.count("Error:") == 1
        assert err.index("names P5") < err.index("names P4")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir, phases={"2": {"status": "merged"}, "3": {"status": "in_progress"},
                                   "4": {"status": "pending"}})
        _refused(slice_dir, with_flags(DEFECT, proposal=TO_P4), unrun("--proposal", "P4"))


def test_a_proposal_may_name_a_phase_run_or_running_an_entry_for_another_slice_or_a_plan():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        for proposal in ("fix now in P3, the phase under review",
                         "reopen P2's lift: it is merged"):
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=proposal))
            assert code == 0, err
        # a phase stamped done is not refused whatever state.json says
        (slice_dir / "state.json").write_text(json.dumps({"phases": {}}))
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(DEFECT, proposal="reopen P2's lift"))
        assert code == 0, err
        # an entry for another slice reaches that slice, not this run's P4
        code, out, err = run_cli("append", slice_dir,
                                 *with_flags(DEFECT, proposal=TO_P4, **{"for": "12"}))
        assert code == 0, err
        assert entry_of(slice_dir, out.strip())["proposal"] == TO_P4
        # the functions the loops call are not checked
        close_out.append_entry(slice_dir, "Bugs", "h", "b", consequence="c", proposal=TO_P4)
    for state in (False, "{not json"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            running(slice_dir, state=False)
            if state:
                (slice_dir / "state.json").write_text(state)
            # no state.json is the plan loop, before any run; an unreadable one
            # is not checked
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=TO_P4))
            assert code == 0, err


def test_only_the_proposal_names_a_phase_and_only_as_a_whole_token():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, headline="P4 rewrites the lift", body="P4 reads it twice",
            consequence="P4 ships it wrong", proposal="Fix now: one edit."))
        assert code == 0, err
        for proposal in ("fold it into P40's rework", "P4a takes it",
                         "PilotApp reads it", "XP4 and P4_x are no phase"):
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=proposal))
            assert code == 0, (proposal, err)
        for proposal in ("in P4's lift", "in P4, now", "now (P4)", "in P4."):
            _refused(slice_dir, with_flags(DEFECT, proposal=proposal),
                     unrun("--proposal", "P4"))


def test_amend_and_propose_refuse_a_proposal_naming_a_phase_still_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                      # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))         # B2
        _amend_refused(slice_dir, "B1", ["--proposal", TO_P4], unrun("--proposal", "P4"))
        # the entry's own for, or the one the amend gives, is in effect
        assert _amend(slice_dir, "B2", "--proposal", TO_P4)[0] == 0
        _amend_refused(slice_dir, "B2", ["--proposal", "fix in P5", "--for", "none"],
                       unrun("--proposal", "P5"))
        code, _, err = _amend(slice_dir, "B1", "--proposal", "fix in P5", "--for", "31")
        assert code == 0, err
        # an amend that gives no proposal is not checked, whatever the entry holds
        close_out.propose_entry(slice_dir, "B2", "the run loop", "fix in P4")
        assert _amend(slice_dir, "B2", "--for", "none")[0] == 0
        assert _amend(slice_dir, "B2", "--headline", "P4 rewrites the lift")[0] == 0
        # an entry that is not there is reported as such
        code, _, err = _amend(slice_dir, "B9", "--proposal", TO_P4)
        assert code == 2 and "no entry B9" in err and "names P4" not in err, err
        # propose: the stored entry's for is the one in effect
        before = _files(slice_dir)
        code, out, err = run_cli("propose", slice_dir, "B2", "--by", WU, "--text", "-",
                                 stdin="fix it\nin P4")
        assert code == 2 and not out and unrun("the proposal", "P4") in err, err
        assert _files(slice_dir) == before
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text", TO_P4)
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["proposal"] == TO_P4
        code, _, err = run_cli("propose", slice_dir, "B9", "--by", WU, "--text", TO_P4)
        assert code == 2 and "no entry B9" in err and "names P4" not in err, err


def test_worklist_names_what_waits_and_what_is_asked():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        code, out, _ = run_cli("worklist", slice_dir)
        assert code == 0 and out.strip() == "nothing waits for the wrap-up"
        close_out.append_entry(slice_dir, "Bugs", "unlabelled", "b", consequence="c")  # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))             # B2
        run_cli("append", slice_dir, *with_flags(DEFECT, fix="one-edit",
                                                 area="plain", severity="minor"))      # B3
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="unknown"))           # B4
        run_cli("append", slice_dir, *DEFECT)                                          # B5
        run_cli("append", slice_dir, *IMPROVEMENT)                                     # I1
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))             # B6
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="ordinary-condition",
                                                 signal="loud"))                        # B7
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="severe"))                      # B8
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="degraded"))                    # B9
        run_cli("append", slice_dir, *ACTION)                                          # A1
        asked = {e["id"]: a.split(" — ")[0] for e, a in close_out.worklist(slice_dir)}
        # B6 and B7 the table closed: a closed entry waits for nobody
        assert asked == {"B1": "label", "B2": "fold", "B3": "fix", "B4": "look",
                         "B5": "fix or card", "I1": "improve", "B8": "note", "A1": "vet"}
        items = {e["id"]: a for e, a in close_out.worklist(slice_dir)}
        assert items["B2"] == "fold — fold it into slice 012"
        code, out, _ = run_cli("worklist", slice_dir)
        lines = out.splitlines()
        assert lines[0] == "8 entries wait for the wrap-up"
        assert items["A1"] == ("vet — before the operator reads it: what a command settles, "
                               "a proposal where none, its vehicle")
        i = lines.index("B3 · fix")
        assert lines[i + 1] == "    controller: the status line is wrong · minor"
        assert lines[i + 2].startswith("    Triage: defect · shows on an ordinary condition")
        assert lines[i + 3] == "    Consequence: an operator reads a wrong status"
        assert lines[i + 4] == "B4 · look — give the label the author could not"
        # the proposal, where the entry has one, after the Consequence
        i = lines.index("I1 · improve — a small change, within the bar")
        assert lines[i + 3:i + 5] == ["    Consequence: none",
                                      "    Proposal: Drop it now: one caller, one edit."]
        # a mark takes the entry off the list; a struck one is off it too
        restated(slice_dir, "B5")
        close_out.propose_entry(slice_dir, "B5", "wrap-up", "more than the bar", mark="card")
        close_out.strike_entry(slice_dir, "B3", "fixed", commit="abc123")
        remaining = [e["id"] for e, _ in close_out.worklist(slice_dir)]
        assert remaining == ["B1", "B2", "B4", "I1", "B8", "A1"]
        # an entry the operator ruled on is theirs: it waits for nobody
        answer(slice_dir, "B4", answer="card it", by="pvginkel")
        remaining = [e["id"] for e, _ in close_out.worklist(slice_dir)]
        assert remaining == ["B1", "B2", "I1", "B8", "A1"]
        close_out.strike_entry(slice_dir, "B1", "x")
        for eid in ("B2", "I1", "B8", "A1"):
            close_out.leave_entry(slice_dir, eid, "w", "t")
        # nothing on the list, and what is owed before the push stands alone
        assert close_out.worklist(slice_dir) == []
        code, out, _ = run_cli("worklist", slice_dir)
        assert code == 0 and out.startswith("7 entries owed before the push — "), out


REVIEWER = "code-reviewer, slice review 1"


def test_a_closed_entry_waits_for_nobody_whoever_notes_it():
    """The wrap-up's `check` and `recheck` second looks at what the table
    closed went in 0.10.146: over 37 slices of a month they never fired, and
    the three in the corpus changed nothing (the unhobbling read's H7)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))     # B1, broken
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="degraded"))           # B2
        assert close_out.table_route(entry_of(slice_dir, "B1"))[0] == "closed:fault"
        code, _, err = run_cli("note", slice_dir, "B2", "--by", REVIEWER,
                               "--text", "its impact is wrong: the flow breaks")
        assert code == 0, err
        assert close_out.worklist(slice_dir) == []


def test_a_for_folds_only_into_a_slice_still_unplanned_and_a_finished_one_drops_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        root = slice_dir.parent
        plan(root / "051_planned", how="plan")
        close_out.init_report(slice_dir)
        easy = with_flags(DEFECT, fix="one-edit", area="plain")
        run_cli("append", slice_dir, *with_flags(easy, **{"for": "12"}))           # B1
        run_cli("append", slice_dir, *with_flags(easy, **{"for": "51"}))           # B2
        assert [(e["id"], a.split(" — ")[0]) for e, a in close_out.worklist(slice_dir)] \
            == [("B1", "fold"), ("B2", "vet")]
        counts = close_out.entry_counts(slice_dir)
        assert (counts["to you"], counts["wrap-up"]) == (1, 1)
        assert route_of(slice_dir, "B2") == FOR_PLANNED
        assert route_of(slice_dir, "B1") == ("wrap-up:fold",
                                             "the wrap-up — fold into slice 012")
        # 012 runs and is completed: B1 goes where its other labels send it
        (root / "012_later_slice").rename(root / "completed" / "012_later_slice")
        assert [(e["id"], a.split(" — ")[0]) for e, a in close_out.worklist(slice_dir)] \
            == [("B1", "fix"), ("B2", "vet")]
        assert route_of(slice_dir, "B1") == ("wrap-up:fix", "the wrap-up — fix")
        assert FOR_PLANNED[1] in close_out.show_view(slice_dir, ["B2"])


# -- fold: an entry into a later slice's slice.md ------------------------------------

FOLD_SLICE = "018_dev_and_prd_stages"
PROSE = with_flags(DEFECT, kind="prose", headline="design/engine-and-sync.md names "
                   "the wrong table", body="line one\n\nline two", area=None,
                   fix="one-edit", repo="PilotAppSpecs")


def _fold_repo(tmp, git_init=True):
    """A spec repo with slice 018 reporting, an unplanned 011 in the backlog
    whose slice.md ends in blank lines, and the tree committed."""
    slice_dir = make_slice(tmp, name=FOLD_SLICE, later=("012_later_slice",))
    target = slice_dir.parent / "backlog" / "011_x" / "slice.md"
    target.parent.mkdir()
    target.write_text("# Slice 011\n\nthe ask\n\n\n")
    close_out.init_report(slice_dir)
    if git_init:
        git(slice_dir.parent.parent, "init", "-q")
        git(slice_dir.parent.parent, "add", ".")
        git(slice_dir.parent.parent, "commit", "-q", "--no-verify", "-m", "seed")
    return slice_dir, target


def _staged(spec):
    return subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=spec,
                          check=True, capture_output=True, text=True).stdout.split()


def _fold(slice_dir, eid, *flags):
    return run_cli("fold", slice_dir / "close-out.md", eid, *flags)


def _fold_refused(slice_dir, eid, flags, *needles):
    spec = slice_dir.parent.parent
    before = {p: p.read_bytes() for p in spec.rglob("*") if p.is_file()
              and ".git" not in p.parts}
    code, out, err = _fold(slice_dir, eid, *flags)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    after = {p: p.read_bytes() for p in spec.rglob("*") if p.is_file()
             and ".git" not in p.parts}
    assert after == before
    return err


def _quoted(slice_dir, eid):
    return "\n".join(f"> {line}" if line else ">"
                     for line in close_out.show_view(slice_dir, [eid]).split("\n"))


def test_fold_appends_the_entry_verbatim_under_its_intro_and_stages_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        assert run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))[0] == 0
        files = _files(slice_dir)
        code, out, err = _fold(slice_dir, "P1", "--date", "2026-10-20")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        assert out == (
            "folded P1 into slices/backlog/011_x/slice.md (staged) — commit it, then: "
            f"close_out.py strike {report_arg} P1 --reason \"folded into slice 011\" "
            "--commit <sha> --by <you>\n")
        quoted = _quoted(slice_dir, "P1")
        assert target.read_text() == (
            "# Slice 011\n\nthe ask\n"
            "\n"
            "Slice 018's close-out, entry P1, verbatim (`close_out.py show`, 2026-10-20; "
            "report\n`slices/018_dev_and_prd_stages/close-out.md`):\n"
            "\n" + quoted + "\n")
        assert quoted.startswith("> ### P1 — design/engine-and-sync.md names the wrong "
                                 "table\n>\n> line one\n>\n> line two\n")
        assert quoted.endswith("> **Route:** the wrap-up — fold into slice 011")
        assert "> \n" not in target.read_text()
        assert _staged(spec) == ["slices/backlog/011_x/slice.md"]
        # neither the store nor the report is written: the strike is the caller's
        assert _files(slice_dir) == files
        assert entry_of(slice_dir, "P1")["strike"] is None
        # the printed strike works as printed, once the placeholders are filled
        code, _, err = run_cli("strike", report_arg, "P1", "--reason",
                               "folded into slice 011", "--commit", "abc123",
                               "--by", "wrap-up")
        assert code == 0, err


def test_fold_of_a_ruled_entry_prints_the_rule_that_records_it_once_pushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(ACTION, headline="controller: action 1"))
        assert code == 0, err
        close_out.render_report(slice_dir)
        _answered(slice_dir, A1="answer: fold into 011\nby: op\n")
        assert close_out.absorb_report(slice_dir) == ["A1  answered by op: fold into 011"]
        code, out, err = _fold(slice_dir, "A1", "--into", "11")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        # the continuation records a ruling with `rule`, the commit pushed first
        assert out == (
            "folded A1 into slices/backlog/011_x/slice.md (staged) — commit and push it, "
            f"then: close_out.py rule {report_arg} A1 --did \"folded into slice 011\" "
            "--commit <sha>\n")
        assert entry_of(slice_dir, "A1")["strike"] is None
        # the printed rule works as printed, once the fold is committed and pushed
        git(spec, "branch", "-M", "main")
        git(spec, "remote", "add", "origin", str(_bare(tmp)))
        git(spec, "commit", "-q", "--no-verify", "-m", "fold A1")
        git(spec, "push", "-q", "-u", "origin", "main")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=spec, check=True,
                             capture_output=True, text=True).stdout.strip()
        code, _, err = run_cli("rule", report_arg, "A1", "--did", "folded into slice 011",
                               "--commit", sha)
        assert code == 0, err
        a1 = entry_of(slice_dir, "A1")
        assert a1["ruling"]["did"] == "folded into slice 011"
        assert a1["strike"]["commit"] == sha


def test_fold_into_names_the_slice_for_an_entry_without_for_or_another_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        backlog = slice_dir.parent / "backlog" / "031_in_the_backlog" / "slice.md"
        backlog.write_text("the ask\n")
        git(spec, "add", ".")
        git(spec, "commit", "-q", "--no-verify", "-m", "031")
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))        # P1
        code, out, err = _fold(slice_dir, "B1", "--into", "031_in_the_backlog")
        assert code == 0, err
        assert out.startswith("folded B1 into slices/backlog/031_in_the_backlog/slice.md "
                              "(staged)")
        assert '--reason "folded into slice 031"' in out
        text = backlog.read_text()
        assert text.startswith("the ask\n\nSlice 018's close-out, entry B1, verbatim "
                               f"(`close_out.py show`, {close_out._today()}; report\n")
        assert text.endswith("\n\n" + _quoted(slice_dir, "B1") + "\n")
        # --into stands in for a `for` that names another slice
        code, out, err = _fold(slice_dir, "P1", "--into", "31")
        assert code == 0, err
        assert backlog.read_text().endswith(_quoted(slice_dir, "P1") + "\n")
        assert "entry P1" not in target.read_text()
        assert _staged(spec) == ["slices/backlog/031_in_the_backlog/slice.md"]


def test_fold_refuses_what_it_cannot_fold_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        root = slice_dir.parent
        for name in ("051_planned", "052_seeded"):
            (root / "backlog" / name).mkdir()
            (root / "backlog" / name / "slice.md").write_text("the ask\n")
        plan(root / "backlog" / "051_planned")
        plan(root / "backlog" / "052_seeded", how="plan")
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "11"}))       # B2
        run_cli("strike", slice_dir, "B2", "--reason", "fixed in abc")
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))       # B3
        _fold_refused(slice_dir, "B1", [], "B1 has no `for` label", "--into")
        _fold_refused(slice_dir, "B2", [], "B2 is struck", "fixed in abc")
        _fold_refused(slice_dir, "B1", ["--into", "18"], "the report's own slice")
        _fold_refused(slice_dir, "B1", ["--into", "018_dev_and_prd_stages"],
                      "the report's own slice")
        # no folder at all: not created yet, and the entry is the operator's to hold
        _fold_refused(slice_dir, "B1", ["--into", "99"], "--into 99: slice 099 is not "
                      "created yet — the entry comes to the operator, to hold for that "
                      "slice")
        _fold_refused(slice_dir, "B1", ["--into", "2"],                  # completed since
                      "--into 2: no other slice still to run has that number")
        _fold_refused(slice_dir, "B1", ["--into", "next"], "--into next names no slice")
        for planned in ("51", "052"):               # a state.json, a seeded plan.md
            _fold_refused(slice_dir, "B1", ["--into", planned],
                          "is planned or running", "never reads slice.md again",
                          "add a phase or rule on its run")
        # the entry's own for, naming a folder without a slice.md
        _fold_refused(slice_dir, "B3", [], "slices/012_later_slice/slice.md does not "
                                           "exist")
        _fold_refused(slice_dir, "B9", ["--into", "11"], "no entry B9")
        _fold_refused(slice_dir, "B1", ["--into", "11", "--date", "20-10-2026"],
                      "is not YYYY-MM-DD")


def test_fold_refuses_an_entry_the_slice_md_holds_already_wherever_the_report_moved():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))        # P1
        assert _fold(slice_dir, "P1", "--date", "2026-10-20")[0] == 0
        _fold_refused(slice_dir, "P1", [], "holds this fold already",
                      "slice 018's entry P1")
        # the slice is completed and its report moves: still the same fold
        git(spec, "commit", "-q", "--no-verify", "-m", "fold")
        moved = spec / "slices" / "completed" / FOLD_SLICE
        slice_dir.rename(moved)
        _fold_refused(moved, "P1", [], "holds this fold already")
        # the same id from another slice's report, or another id, is another fold
        assert close_out._folded_already(target.read_text(), "018", "P1", FOLD_SLICE)
        assert not close_out._folded_already(target.read_text(), "019", "P1", "019_other")
        assert not close_out._folded_already(target.read_text(), "018", "P2", FOLD_SLICE)


def test_fold_reports_a_staging_that_fails_and_leaves_the_fold():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp, git_init=False)
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "011_x"}))     # P1
        code, out, err = _fold(slice_dir, "P1")
        assert code == 2 and not out, (code, out, err)
        assert "folded P1 into slices/backlog/011_x/slice.md, but staging it failed" in err
        assert "git -C" in err and "add -- slices/backlog/011_x/slice.md" in err
        assert "The fold stays in slice.md, unstaged" in err
        assert "close_out.py strike" in err
        assert target.read_text().endswith(_quoted(slice_dir, "P1") + "\n")

        def hang(argv, **kw):
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))

        target.write_text("the ask\n")
        real = close_out.subprocess.run
        close_out.subprocess.run = hang
        try:
            code, _, err = _fold(slice_dir, "P1")
        finally:
            close_out.subprocess.run = real
        assert code == 2 and "did not answer within 30s" in err, err
        assert "entry P1" in target.read_text()


def test_fold_intro_wraps_at_100_without_breaking_a_backticked_span():
    short = close_out._fold_intro("7", "B1", "2026-10-20", "x/close-out.md")
    assert short == ("Slice 7's close-out, entry B1, verbatim (`close_out.py show`, "
                     "2026-10-20; report `x/close-out.md`):")
    for n in range(40):
        intro = close_out._fold_intro("0" * n + "18", "P1", "2026-10-20",
                                      "slices/completed/018_a-b_c/close-out.md")
        lines = intro.split("\n")
        assert all(len(line) <= 100 for line in lines), intro
        assert all(line.count("`") % 2 == 0 for line in lines), intro
        assert " ".join(lines) == close_out.FOLD_INTRO.format(
            own="0" * n + "18", eid="P1", date="2026-10-20",
            report="slices/completed/018_a-b_c/close-out.md")


def test_fold_is_in_the_verb_block_and_writes_no_store():
    assert close_out.verb_usage("fold").splitlines()[0] == (
        "close_out.py fold <close-out.md> <id> [--into SLICE] [--date DATE]")


# -- fold: into the incoming_rulings.md of a slice its preparer seeded ---------------

SEEDED_DIR = "slices/backlog/061_seeded"


def _seeded(slice_dir):
    """Slice 061 in the backlog, its plan.md seeded by its preparer (SEEDED_PLAN),
    its slice.md read already, the two committed."""
    folder = slice_dir.parent / "backlog" / "061_seeded"
    folder.mkdir()
    (folder / "slice.md").write_text("# Slice 061\n\nthe ask\n")
    (folder / "plan.md").write_text(SEEDED_PLAN)
    spec = slice_dir.parent.parent
    git(spec, "add", ".")
    git(spec, "commit", "-q", "--no-verify", "-m", "061 seeded")
    return folder


def _bullet(slice_dir, eid, day):
    """The bullet a fold of `eid` into incoming_rulings.md writes."""
    intro = close_out._fold_intro("018", eid, day, f"slices/{FOLD_SLICE}/close-out.md",
                                  bullet=True)
    return intro + "\n" + "\n".join(f"  > {line}" if line else "  >" for line in
                                    close_out.show_view(slice_dir, [eid]).split("\n"))


def _plan_loop():
    """plan_loop, loaded as its own suite loads it, for the reader of the file."""
    spec = importlib.util.spec_from_file_location(
        "plan_loop", Path(__file__).resolve().parent / "plan_loop.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _plan_loop_folds(folder):
    """What the plan loop does with a committed incoming_rulings.md before a
    writer pass: its text into plan.md's rulings section, the file gone."""
    pl = _plan_loop()
    incoming = folder / "incoming_rulings.md"
    body, heading, _, _ = pl.incoming_rulings(incoming.read_text())
    assert heading is None
    plan_md = folder / "plan.md"
    plan_md.write_text(pl.fold_into_rulings(plan_md.read_text(), body))
    spec = folder.parents[2]
    git(spec, "rm", "-q", "--", str(incoming))
    git(spec, "add", "--", str(plan_md))
    git(spec, "commit", "-q", "--no-verify", "-m", "fold the rulings")


def test_fold_into_a_slice_its_preparer_seeded_appends_a_bullet_to_incoming_rulings():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        folder = _seeded(slice_dir)
        incoming = folder / "incoming_rulings.md"
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "61"}))        # P1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B1
        files = _files(slice_dir)
        code, out, err = _fold(slice_dir, "P1", "--date", "2026-10-20")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        assert out == (
            f"folded P1 into {SEEDED_DIR}/incoming_rulings.md (staged) — commit it, then: "
            f"close_out.py strike {report_arg} P1 --reason \"folded into slice 061\" "
            "--commit <sha> --by <you>\n")
        first = _bullet(slice_dir, "P1", "2026-10-20")
        assert incoming.read_text() == first + "\n"
        assert first.startswith(
            "- From slice 018's close-out, entry P1, verbatim (`close_out.py show`, "
            "2026-10-20; report\n  `slices/018_dev_and_prd_stages/close-out.md`):\n"
            "  > ### P1 — design/engine-and-sync.md names the wrong table\n  >\n"
            "  > line one\n  >\n  > line two\n")
        assert "> \n" not in incoming.read_text()
        # slice.md, read already, and plan.md, the loop's, are left alone
        assert (folder / "slice.md").read_text() == "# Slice 061\n\nthe ask\n"
        assert (folder / "plan.md").read_text() == SEEDED_PLAN
        assert _staged(spec) == [f"{SEEDED_DIR}/incoming_rulings.md"]
        assert _files(slice_dir) == files
        # a second entry appends a bullet, one blank line between
        assert _fold(slice_dir, "B1", "--date", "2026-10-21")[0] == 0
        assert incoming.read_text() == (first + "\n\n" + _bullet(slice_dir, "B1", "2026-10-21")
                                        + "\n")
        # the same entry again is refused, nothing written
        _fold_refused(slice_dir, "P1", [], f"{SEEDED_DIR}/incoming_rulings.md holds this "
                      "fold already — slice 018's entry P1; nothing was folded")
        # ...and still once the caller committed it and the plan loop moved its
        # text into plan.md
        git(spec, "commit", "-q", "--no-verify", "-m", "the folds")
        _plan_loop_folds(folder)
        assert not incoming.exists()
        _fold_refused(slice_dir, "P1", [], f"{SEEDED_DIR}/plan.md holds this fold "
                      "already — slice 018's entry P1")
        _fold_refused(slice_dir, "B1", [], f"{SEEDED_DIR}/plan.md holds this fold already")
        assert not incoming.exists()
        # another entry starts the file again
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B2
        assert _fold(slice_dir, "B2", "--date", "2026-10-22")[0] == 0
        assert incoming.read_text() == _bullet(slice_dir, "B2", "2026-10-22") + "\n"
        # the bullet's intro, wrapped and indented, is the fold; another id, or
        # another slice's report, is another
        assert close_out._folded_already(first, "018", "P1", FOLD_SLICE)
        assert not close_out._folded_already(first, "018", "P2", FOLD_SLICE)
        assert not close_out._folded_already(first, "019", "P1", "019_other")


def test_a_fold_into_incoming_rulings_reads_as_the_plan_loop_reads_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        folder = _seeded(slice_dir)
        # a body with a heading and a fence of its own: quoted, neither is the file's
        run_cli("append", slice_dir, *with_flags(
            PROSE, body="line one\n\n## a heading in the body\n\n```\n### P9 — fenced\n```",
            **{"for": "61"}))                                                    # P1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B1
        for eid in ("P1", "B1"):
            assert _fold(slice_dir, eid)[0] == 0
        pl = _plan_loop()
        body, heading, count, senders = pl.incoming_rulings(
            (folder / "incoming_rulings.md").read_text())
        assert (heading, count, senders) == (None, 2, ["018"])
        folded = pl.fold_into_rulings(SEEDED_PLAN, body)
        assert folded == SEEDED_PLAN.replace("\n\n## Task shape",
                                             "\n\n" + body + "\n\n## Task shape")
        assert pl.rulings_said(count, senders) == "2 rulings from slice 018"
        # the plan it leaves is still one its preparer seeded, with no phase
        (folder / "plan.md").write_text(folded)
        assert close_out._stage(folder) == "planning"


# -- rule, the read-back, close ------------------------------------------------------


def _files(slice_dir):
    """The store and the two rendered files, as bytes; None for a file that is not
    there."""
    return tuple((slice_dir / name).read_bytes() if (slice_dir / name).exists() else None
                 for name in ("close-out.json", "close-out.md", "close-out-record.md"))


# -- settle: a criterion owed after an operator's action ------------------------------

DEPLOY = "the operator runs the deploy against prd"


def _criterion(vid, owed_after=None, verdict=None, evidence=(), desc="d"):
    item = {"id": vid, "area": "deploy", "description": desc}
    if owed_after is not None:
        item["owed_after"] = owed_after
    item.update(verdict=verdict, rationale="", evidence=list(evidence))
    return item


def _owed_slice(tmp, items, store=True, **dump):
    slice_dir = make_slice(tmp)
    (slice_dir / "verification.json").write_text(
        json.dumps({"items": items}, **{"indent": 2, **dump}) + "\n")
    if store:
        close_out.init_report(slice_dir)
    return slice_dir


def _verification(slice_dir):
    return {i["id"]: i for i in
            json.loads((slice_dir / "verification.json").read_text())["items"]}


def _seed_owed(slice_dir, vid, after):
    """The action plan_loop.py seeded before 0.10.178 for a criterion owed
    after anything but a push hold: no `settles`, known by its headline."""
    return close_out.append_entry(
        slice_dir, "Outstanding actions", f"Settle {vid} after {after}",
        f"{vid} — d\n\n`verification.json` marks {vid} owed after: {after}. The run "
        "cannot take that action; settle the criterion once it has happened.",
        consequence=f"{vid} stays unproven until then; the test phase does not settle it.",
        provenance="read — `verification.json`'s `owed_after`, seeded by the plan loop",
        proposal=f"When that has happened, say so: the session settles {vid} in "
                 "verification.json.")


def _seed_hold(slice_dir, rows):
    """The action plan_loop.py seeded before 0.10.178 for a `## Push holds`
    repo with criteria owed after the push: no `settles`, known by its rows."""
    return close_out.append_entry(
        slice_dir, "Outstanding actions", "Push HelmCharts by hand when its hold lifts",
        "`plan.md`'s `## Push holds` section holds `../HelmCharts`: review first\n\n"
        "Criteria owed after that push — the run cannot prove them, so they stay open "
        "until the push lands and are settled after it:\n\n" + "\n".join(rows),
        consequence="until you push it, nothing HelmCharts deploys carries the slice.",
        provenance="read — `plan.md`'s `## Push holds`, seeded by the plan loop",
        proposal="Push it when the hold lifts, then say so.")


def test_settle_writes_the_verdict_and_strikes_the_action_that_waited_on_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V16", verdict="pass", evidence=["suite green"]),
            _criterion("V17", DEPLOY, "owed", ["helm template renders"])])
        _seed_owed(slice_dir, "V17", DEPLOY)                                     # A1
        _seed_owed(slice_dir, "V171", DEPLOY)                                    # A2
        before = _verification(slice_dir)["V16"]
        code, out, err = run_cli("settle", slice_dir / "close-out.md", "V17",
                                 "--verdict", "pass", "--evidence",
                                 "the operator: deployed, the pod is green",
                                 "--by", "close-out session")
        assert code == 0, err
        today = close_out._today()
        assert out.splitlines() == [
            "V17 settled pass in verification.json",
            f"### ~~A1 — Settle V17 after {DEPLOY}~~ — settled V17 pass in "
            "verification.json; struck by close-out session"]
        v = _verification(slice_dir)
        assert v["V17"] == {
            "id": "V17", "area": "deploy", "description": "d", "owed_after": DEPLOY,
            "verdict": "pass", "rationale": f"Settled pass after {DEPLOY}, {today}.",
            "evidence": ["helm template renders",
                         "the operator: deployed, the pod is green"]}
        assert v["V16"] == before
        a1, a2 = store(slice_dir)["entries"]
        assert a1["strike"] == {"reason": "settled V17 pass in verification.json",
                                "by": "close-out session", "date": today, "commit": None}
        assert a2["strike"] is None                                    # V171 is not V17
        close_out.render_report(slice_dir)
        assert "### ~~A1 — Settle V17 after" in (slice_dir / "close-out-record.md").read_text()


def test_settle_finds_its_action_by_the_field_whatever_its_headline_says():
    """The field wins over the words an action without it is read by, and
    every such action shows its criteria, a restatement or not."""
    act = "Open a shared link on the live site"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V01", DEPLOY, "owed"), _criterion("V06b", DEPLOY, "owed"),
            _criterion("V09", DEPLOY, "owed")])
        seeded = {"consequence": "V01, V06b stay unproven until then; acceptance does "
                                 "not settle them.",
                  "provenance": f"read — verification.json, {close_out.SEEDED}",
                  "proposal": "When that has happened, say so: the session settles V01, "
                              "V06b in verification.json."}
        assert close_out.seed_action(slice_dir, act, "1. Open it.", **seeded,
                                     settles=["V01", "V06b"]) == ("A1", "entered")
        assert close_out.seed_action(slice_dir, "Settle V01 after the deploy", "b", **seeded,
                                     settles=["V09"]) == ("A2", "entered")
        assert "**Settles:** V01, V06b" in close_out.show_view(slice_dir, ["A1"])
        close_out.restate_entry(slice_dir, "A1", "wrap-up", "Try the link", "Try it.")
        close_out.render_report(slice_dir)
        text = (slice_dir / "close-out.md").read_text()
        assert "## Try the link\n\nTry it.\n\n**Settles:** V01, V06b\n" in text
        close_out.settle_criterion(slice_dir, "V01", "pass", ["opened"])
        a1, a2 = store(slice_dir)["entries"]
        assert a1["strike"] is None and a2["strike"] is None
        assert a1["notes"][-1]["text"] == [
            "V01 settled pass in verification.json; V06b still owed."]
        close_out.settle_criterion(slice_dir, "V06b", "fail", ["a 404"])
        a1, a2 = store(slice_dir)["entries"]
        assert a1["strike"]["reason"] == \
            "settled V01 pass, V06b fail in verification.json"
        assert a2["strike"] is None
        close_out.settle_criterion(slice_dir, "V09", "pass", ["seen"])
        assert close_out.live_ids(slice_dir) == set()


def test_settle_replaces_the_rationale_adds_the_evidence_and_needs_no_store():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [_criterion("V03", "../HelmCharts")], store=False)
        item = _verification(slice_dir)["V03"]
        item.update(rationale="offline half proven", evidence="helm lint clean")
        (slice_dir / "verification.json").write_text(
            json.dumps({"items": [item]}, indent=2) + "\n")
        code, out, err = run_cli("settle", slice_dir, "V03", "--verdict", "fail",
                                 "--evidence", "the rollout stalled",
                                 "--evidence", "-", "--rationale",
                                 "The pod never went ready after the push.",
                                 stdin="kubectl rollout status: timed out\n")
        assert code == 0, err
        assert out.splitlines() == ["V03 settled fail in verification.json"]
        assert _verification(slice_dir)["V03"] == dict(
            item, verdict="fail", rationale="The pod never went ready after the push.",
            evidence=["helm lint clean", "the rollout stalled",
                      "kubectl rollout status: timed out"])
        assert not (slice_dir / "close-out.json").exists()
        assert not (slice_dir / "close-out.md").exists()
        # --help says --rationale replaces the whole, and what goes in without it
        code, out, _ = run_cli("settle", "--help")
        assert code == 0
        assert ("--rationale RATIONALE replaces the criterion's whole rationale; when "
                "omitted, `Settled <verdict> after <owed_after>, <date>.` goes after the "
                "rationale it holds") in " ".join(out.split())


# What Acceptance proves offline of a criterion owed after an action: the
# rationale a settle without --rationale must keep (AIWF-245's V04).
OFFLINE_HALF = ("Offline: present() calls draw_bitmap then waits on "
                "on_frame_buf_complete semaphore (cleared after the swap), so it returns "
                "only after the refill took the buffer. On the display: no stale or torn "
                "areas in a changing view or scrolling list.")


def _settle_held(tmp, name, held, verdict="pass", evidence="the operator: seen on the display"):
    """V04, owed after DEPLOY with `held` as its rationale, settled through
    the CLI without --rationale; its rationale after the settle."""
    slice_dir = _owed_slice(Path(tmp) / name, [
        dict(_criterion("V04", DEPLOY, "owed", ["suite green"]), rationale=held)])
    code, _, err = run_cli("settle", slice_dir, "V04", "--verdict", verdict,
                           "--evidence", evidence)
    assert code == 0, err
    return _verification(slice_dir)["V04"]["rationale"]


def test_settle_without_a_rationale_puts_its_sentence_after_the_one_held():
    today = close_out._today()
    settled = f"Settled pass after {DEPLOY}, {today}."
    with tempfile.TemporaryDirectory() as tmp:
        for name, held, expected in (
                ("offline", OFFLINE_HALF, f"{OFFLINE_HALF} {settled}"),
                # no sentence punctuation at its end: a `.` closes it first
                ("open", "  Earned what the run can prove  ",
                 f"Earned what the run can prove. {settled}"),
                ("bang", "Proven offline!", f"Proven offline! {settled}")):
            assert _settle_held(tmp, name, held) == expected, name


def test_settle_replaces_a_needs_placeholder_and_keeps_any_other_rationale():
    today = close_out._today()
    settled = f"Settled pass after {DEPLOY}, {today}."
    with tempfile.TemporaryDirectory() as tmp:
        assert _settle_held(tmp, "needs", "Needs the display.") == settled
        assert _settle_held(tmp, "other", "Only a display shows it.") == \
            f"Only a display shows it. {settled}"
    # the rule, case by case: replaced where the held one is nothing or the
    # one-sentence placeholder, followed by the sentence everywhere else
    for held in (None, "", "  ", 7, "Needs the display.", "Needs the garage display",
                 "Needs a memory line from the display.", "  Needs the display?  "):
        assert close_out._settled_rationale(held, "pass", DEPLOY, today) == settled, held
    for held in ("Only a display shows it.",
                 "Earned what the run can prove; remaining needs the display.",
                 "Needs the display; the offline half is proven.",
                 "Needs the display. Offline: proven.",
                 "Needs: the display.", "Needsless to say, proven.", OFFLINE_HALF):
        assert close_out._settled_rationale(held, "pass", DEPLOY, today) == \
            f"{held} {settled}", held


def test_settling_again_replaces_the_sentence_an_earlier_settle_wrote():
    today = close_out._today()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            dict(_criterion("V04", DEPLOY, "owed", ["suite green"]), rationale=OFFLINE_HALF)])
        _seed_owed(slice_dir, "V04", DEPLOY)                                     # A1
        assert run_cli("settle", slice_dir, "V04", "--verdict", "fail",
                       "--evidence", "the operator: torn rows on the display")[0] == 0
        assert _verification(slice_dir)["V04"]["rationale"] == \
            f"{OFFLINE_HALF} Settled fail after {DEPLOY}, {today}."
        code, out, err = run_cli("settle", slice_dir, "V04", "--verdict", "pass",
                                 "--evidence", "the operator: redrawn, no tearing")
        assert code == 0, err
        assert out.splitlines()[0] == "V04 settled pass in verification.json, replacing fail"
        # the fail sentence is gone, not stacked; the offline half stays
        v04 = _verification(slice_dir)["V04"]
        assert v04["rationale"] == f"{OFFLINE_HALF} Settled pass after {DEPLOY}, {today}."
        assert v04["evidence"] == ["suite green", "the operator: torn rows on the display",
                                   "the operator: redrawn, no tearing"]
        # the history note keeps the whole rationale it replaced
        assert entry_of(slice_dir, "A1")["notes"][-1]["text"][2] == (
            f"Its rationale was: {OFFLINE_HALF} Settled fail after {DEPLOY}, {today}.")
        # the same settle repeated changes nothing, and writes nothing
        verification = (slice_dir / "verification.json").read_bytes()
        files = _files(slice_dir)
        code, out, err = run_cli("settle", slice_dir, "V04", "--verdict", "pass",
                                 "--evidence", "the operator: redrawn, no tearing")
        assert code == 2 and not out and "settle changes nothing on V04" in err, err
        assert (slice_dir / "verification.json").read_bytes() == verification
        assert _files(slice_dir) == files
    # only a Settled sentence on the criterion's own owed_after, at the very end,
    # is taken off; text before it is kept, and a first settle takes nothing off
    earlier = f"Settled pass after {DEPLOY}, 2026-11-01."
    for held, again, expected in (
            (earlier, True, f"Settled fail after {DEPLOY}, {today}."),
            (f"Proven offline. {earlier}", True,
             f"Proven offline. Settled fail after {DEPLOY}, {today}."),
            (f"{earlier} Then redeployed.", True,
             f"{earlier} Then redeployed. Settled fail after {DEPLOY}, {today}."),
            ("Settled pass after another action, 2026-11-01.", True,
             "Settled pass after another action, 2026-11-01. "
             f"Settled fail after {DEPLOY}, {today}."),
            (earlier, False, f"{earlier} Settled fail after {DEPLOY}, {today}.")):
        assert close_out._settled_rationale(held, "fail", DEPLOY, today,
                                            again=again) == expected, held


def test_settle_refuses_what_is_not_owed_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V01", verdict="owed"),
            dict(_criterion("V02", DEPLOY, "pass", ["seen", "green"]), rationale="r"),
            _criterion("V03", DEPLOY, "proven offline"),
            _criterion("V04", "  "),
            _criterion("V05", DEPLOY, "owed")])
        _seed_owed(slice_dir, "V02", DEPLOY)                                     # A1
        verification = (slice_dir / "verification.json").read_bytes()
        files = _files(slice_dir)
        ev = ["--verdict", "pass", "--evidence", "seen"]
        for argv, needle in (
                (["V99", *ev], "no criterion V99 in"),
                (["V01", *ev], "V01 has no owed_after"),
                (["V04", *ev], "V04 has no owed_after"),
                (["V03", *ev], "V03's verdict is 'proven offline' already"),
                # settled again with what it holds: its verdict, rationale, evidence
                (["V02", *ev, "--evidence", "green", "--rationale", " r "],
                 "settle changes nothing on V02: it is pass already, with that rationale "
                 "and every --evidence given"),
                (["V05", "--verdict", "pass", "--evidence", " "], "settle needs --evidence"),
                (["V05", *ev, "--rationale", ""], "--rationale is empty")):
            code, _, err = run_cli("settle", slice_dir, *argv)
            assert code == 2 and needle in err, (argv, err)
            assert (slice_dir / "verification.json").read_bytes() == verification
            assert _files(slice_dir) == files
        # argparse's own: a verdict other than pass or fail, no --evidence
        assert run_cli("settle", slice_dir, "V05", "--verdict", "owed",
                       "--evidence", "x")[0] == 2
        assert run_cli("settle", slice_dir, "V05", "--verdict", "pass")[0] == 2
        # a verification.json that is not one
        for text, needle in (("[]", "not an object with an `items` list"),
                             ('{"items": {}}', "not an object with an `items` list"),
                             ("{", "not valid JSON")):
            (slice_dir / "verification.json").write_text(text)
            code, _, err = run_cli("settle", slice_dir, "V05", *ev)
            assert code == 2 and needle in err, (text, err)
            assert (slice_dir / "verification.json").read_text() == text
        (slice_dir / "verification.json").unlink()
        code, _, err = run_cli("settle", slice_dir, "V05", *ev)
        assert code == 2 and "verification.json does not exist" in err
        assert _files(slice_dir) == files


def test_settle_writes_verification_json_in_the_files_own_escaping():
    items = [_criterion("V01", desc="the chart — rendered"),
             _criterion("V02", DEPLOY, "owed", desc="the pod — ready"),
             _criterion("V03", desc="the café’s sign")]
    with tempfile.TemporaryDirectory() as tmp:
        for dump, newline in (({"indent": 2, "ensure_ascii": True}, ""),
                              ({"indent": 4, "ensure_ascii": False}, "\n")):
            slice_dir = Path(tmp) / f"{dump['indent']}" / "slice"
            slice_dir.mkdir(parents=True)
            raw = json.dumps({"items": items}, **dump) + newline
            (slice_dir / "verification.json").write_text(raw)
            code, _, err = run_cli("settle", slice_dir, "V02", "--verdict", "pass",
                                   "--evidence", "deployed — green", "--rationale", "r")
            assert code == 0, err
            new = (slice_dir / "verification.json").read_text()
            expected = [dict(i) for i in items]
            expected[1].update(verdict="pass", rationale="r", evidence=["deployed — green"])
            assert new == json.dumps({"items": expected}, **dump) + newline, dump
            # only V02's verdict, rationale and evidence lines differ
            old_lines, new_lines = raw.splitlines(), new.splitlines()
            changed = [line for line in difflib.ndiff(old_lines, new_lines)
                       if line[:2] in ("- ", "+ ")]
            assert all(re.search(r'"verdict"|"rationale"|"evidence"|deployed|^[-+]\s+\]',
                                 line) for line in changed), changed
            assert ("\\u2014" in new) == dump["ensure_ascii"]
            assert ("—" in new) != dump["ensure_ascii"]
        # a file no setting reproduces takes the nearest: here, indent 4 and the
        # literal dash, the one hand-spaced line normalised with the change
        slice_dir = Path(tmp) / "odd" / "slice"
        slice_dir.mkdir(parents=True)
        raw = json.dumps({"items": items}, indent=4, ensure_ascii=False) + "\n"
        raw = raw.replace('"area": "deploy"', '"area":  "deploy"', 1)
        (slice_dir / "verification.json").write_text(raw)
        code, _, err = run_cli("settle", slice_dir, "V02", "--verdict", "pass",
                               "--evidence", "e", "--rationale", "r")
        assert code == 0, err
        expected = [dict(i) for i in items]
        expected[1].update(verdict="pass", rationale="r", evidence=["e"])
        assert (slice_dir / "verification.json").read_text() == json.dumps(
            {"items": expected}, indent=4, ensure_ascii=False) + "\n"


def test_settling_a_push_holds_criteria_notes_its_action_until_the_last_is_settled():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V01", "../HelmCharts", "owed"),
            _criterion("V02", "../HelmCharts", "owed"),
            _criterion("V03", "../HelmCharts", "owed")])
        _seed_hold(slice_dir, ["- V01 — the chart deploys", "- V02"])           # A1
        _seed_hold(slice_dir, ["- V03 — the other chart"])                       # A2
        _seed_hold(slice_dir, ["- V01 — the chart deploys"])                     # A3
        close_out.strike_entry(slice_dir, "A3", "superseded by A1")
        today = close_out._today()
        code, out, err = run_cli("settle", slice_dir, "V01", "--verdict", "pass",
                                 "--evidence", "the operator pushed; the chart is live")
        assert code == 0, err
        note = "V01 settled pass in verification.json; V02 still owed."
        assert out.splitlines() == ["V01 settled pass in verification.json",
                                    f"A1 noted: settle, {today} — {note}"]
        a1, a2, a3 = store(slice_dir)["entries"]
        assert a1["strike"] is None
        assert a1["notes"] == [{"by": "settle", "date": today, "text": [note]}]
        assert a2["notes"] == [] and a2["strike"] is None
        assert a3["notes"] == [] and a3["strike"]["reason"] == "superseded by A1"
        code, out, err = run_cli("settle", slice_dir, "V02", "--verdict", "fail",
                                 "--evidence", "the second job failed",
                                 "--by", "close-out session")
        assert code == 0, err
        assert out.splitlines() == [
            "V02 settled fail in verification.json",
            "### ~~A1 — Push HelmCharts by hand when its hold lifts~~ — settled V01 "
            "pass, V02 fail in verification.json; struck by close-out session"]
        a1, a2, _ = store(slice_dir)["entries"]
        assert a1["strike"]["reason"] == "settled V01 pass, V02 fail in verification.json"
        assert a1["strike"]["by"] == "close-out session" and len(a1["notes"]) == 1
        assert a2["strike"] is None
        assert _verification(slice_dir)["V03"]["verdict"] == "owed"


def test_settling_again_after_the_close_replaces_the_verdict_and_keeps_the_earlier():
    """A ruling reversed after the report closed: the criterion is settled
    again, each action that answered it keeps the earlier verdict as a
    history note, a strike a settle wrote is written again, any other stays."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V01", "../HelmCharts", "owed"),
            _criterion("V02", DEPLOY, "owed", ["helm template renders"]),
            _criterion("V03", "../HelmCharts", "owed")])
        _seed_owed(slice_dir, "V02", DEPLOY)                                     # A1
        _seed_hold(slice_dir, ["- V01 — the chart deploys", "- V02"])           # A2
        _seed_hold(slice_dir, ["- V02", "- V03"])                                # A3
        code, _, err = run_cli("settle", slice_dir, "V02", "--verdict", "fail",
                               "--evidence", "the pod crash-loops",
                               "--by", "close-out session")
        assert code == 0, err
        close_out.settle_criterion(slice_dir, "V01", "pass", ["the chart is live"])
        assert close_out.close_report(slice_dir, by="run-slice", date="2026-11-01") == (1, [])
        closed = store(slice_dir)["closed"]
        assert closed == {"date": "2026-11-01", "by": "run-slice"}
        a3_strike = entry_of(slice_dir, "A3")["strike"]
        assert a3_strike["reason"].startswith("closed with the report, 2026-11-01")
        first = _verification(slice_dir)["V02"]
        today = close_out._today()
        was_fail = f"Its rationale was: Settled fail after {DEPLOY}, {today}."
        code, out, err = run_cli("settle", slice_dir, "V02", "--verdict", "pass",
                                 "--evidence", "the pod crash-loops",
                                 "--evidence", "the operator: redeployed, green",
                                 "--by", "run-slice")
        assert code == 0, err
        assert out == "\n".join([
            "V02 settled pass in verification.json, replacing fail",
            f"### ~~A1 — Settle V02 after {DEPLOY}~~ — settled V02 pass in "
            "verification.json; struck by run-slice",
            "### ~~A2 — Push HelmCharts by hand when its hold lifts~~ — settled V01 pass, "
            "V02 pass in verification.json; struck by run-slice",
            f"A3 noted: run-slice, {today} — V02 settled again — was: fail", "",
            was_fail]) + "\n"
        # verification.json: the verdict and rationale replaced, the evidence not held
        # yet added after what it holds
        assert _verification(slice_dir)["V02"] == dict(
            first, verdict="pass", rationale=f"Settled pass after {DEPLOY}, {today}.",
            evidence=["helm template renders", "the pod crash-loops",
                      "the operator: redeployed, green"])
        a1, a2, a3 = store(slice_dir)["entries"]
        assert a1["strike"] == {"reason": "settled V02 pass in verification.json",
                                "by": "run-slice", "date": today, "commit": None}
        assert a1["notes"] == [{
            "by": "run-slice", "date": today,
            "text": ["V02 settled again — was: fail", "", was_fail, "",
                     "Strike replaced — was: settled V02 fail in verification.json; "
                     "struck by close-out session"],
            "history": "settled"}]
        assert a2["strike"]["reason"] == "settled V01 pass, V02 pass in verification.json"
        assert a2["notes"][-1]["text"][-1] == (
            "Strike replaced — was: settled V01 pass, V02 fail in verification.json")
        # a strike no settle wrote stays: the note alone keeps the earlier verdict
        assert a3["strike"] == a3_strike
        assert a3["notes"][-1] == {"by": "run-slice", "date": today,
                                   "text": ["V02 settled again — was: fail", "", was_fail],
                                   "history": "settled"}
        assert store(slice_dir)["closed"] == closed
        # `show` gives a history note with the entry
        assert f"run-slice, {today} — V02 settled again — was: fail" in \
            close_out.show_view(slice_dir, ["A1"])
        # the same settle again changes nothing, and writes nothing
        verification = (slice_dir / "verification.json").read_bytes()
        files = _files(slice_dir)
        code, out, err = run_cli("settle", slice_dir, "V02", "--verdict", "pass",
                                 "--evidence", "the operator: redeployed, green")
        assert code == 2 and not out and "settle changes nothing on V02" in err, err
        assert (slice_dir / "verification.json").read_bytes() == verification
        assert _files(slice_dir) == files


# -- render ----------------------------------------------------------------------

def test_render_header_with_and_without_state_and_stamp():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        try:
            close_out.stamp_header(slice_dir)
            raise AssertionError("no state.json must raise")
        except ReportError as e:
            assert "state.json" in str(e)
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        header = close_out.stamp_header(slice_dir)
        assert header == ("Run: 2026-08-14 19:49 → 23:53 · 11 phases (8 planned, "
                          "P9, P10, P11 appended) · 2 bail-outs · doc phase "
                          "done · 1 acceptance round")
        text = (slice_dir / "close-out-record.md").read_text()
        assert "<not yet stamped>" not in text
        block = text[text.index("Run:"):]
        assert " ".join(block.split())[:len(header)] == header
        # an old state file's cost block is ignored: the header carries no cost
        state = dict(STATE, cost={"cost_usd": 118.41, "planner_share": 0.18,
                                  "research_share": 0.04, "rework_share": 0.14})
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert close_out.stamp_header(slice_dir) == header
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.count("Run:") == 1
        # wrapped at the report's width
        assert all(len(line) <= close_out.HEADER_WIDTH for line in record.splitlines())
        # the document opens on its first ask: the run is the record's alone
        run_cli("append", slice_dir, *ACTION)
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        assert "Run:" not in doc and "**The run.**" not in doc
        assert doc.split("---\n\n", 1)[1].startswith("## "), doc


def test_run_header_pieces():
    """What the state does not carry is left out; a bailed run names its
    stage; operator questions are counted among the bail-outs."""
    state = {"created_at": "2026-08-14T19:49:12+02:00",
             "updated_at": "2026-08-15T01:02:03+02:00",
             "run_phase": "bailed", "known_phases": ["1"], "test_rounds": 0}
    assert close_out.run_header(state) == (
        "Run: 2026-08-14 19:49 → 2026-08-15 01:02 · 1 phase · 0 acceptance rounds · run bailed")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "bailout.json").write_text("{}")
        assert close_out.run_header({"run_phase": "docs"}, slice_dir) == \
            "Run: run bailed in the doc phase"
    state = dict(STATE, bailouts=[{"question": True}, {"question": False}])
    assert "2 bail-outs (1 operator question)" in close_out.run_header(state)
    assert "· 0 bail-outs ·" in close_out.run_header(dict(STATE, bailouts=[]))


def test_run_header_says_what_the_wrap_up_did():
    """`wrap-up landed` or `wrap-up left out`, before the doc phase's piece,
    nothing for a wrap-up nothing waited for. An older plugin ran the doc
    phase's ladder for the wrap-up alone in a project with none (`writer:
    false`), and that is no doc phase done."""
    def header(**wrap_up):
        return close_out.run_header(dict(STATE, wrap_up=wrap_up))
    said = " · doc phase done · 1 acceptance round"
    assert header(outcome="landed").endswith("· wrap-up landed" + said)
    assert header(outcome="left_out", reason="the session timed out after 7200s"
                  ).endswith("· wrap-up left out" + said)
    for quiet in (header(outcome="skipped"), header(outcome=None),
                  close_out.run_header(STATE)):
        assert "wrap-up" not in quiet
        assert quiet.endswith(said)
    no_writer = dict(STATE, doc_phase={"stage": "done", "writer": False},
                     wrap_up={"outcome": "landed"})
    text = close_out.run_header(no_writer)
    assert "doc phase" not in text
    assert text.endswith("· wrap-up landed · 1 acceptance round")


def test_run_header_counts_the_runs_own_deliveries():
    """In the order the steps are taken, the fixes pass's rounds apart."""
    rounds = [{"round": 1}, {"round": 2}, {"round": 3, "pass": "fixes"}]
    text = close_out.run_header(dict(STATE, delivery={"rounds": rounds}))
    assert text.endswith("· doc phase done · 2 deliveries · 1 acceptance round")
    for none in (None, {}, {"rounds": rounds[2:]}):
        assert "deliver" not in close_out.run_header(dict(STATE, delivery=none))
    for stage, said in (("delivery", "run in delivery"), ("phases", "run in its phases"),
                        ("sweep", "run in the full test run"),
                        ("consult", "run consult")):    # an older plugin's
        assert close_out.run_header({"run_phase": stage}) == f"Run: {said}"


def test_run_header_counts_the_split_phases_among_the_appended():
    """Refactoring's phases are kept apart from `appended_phases`, in
    its record, and are appended all the same."""
    state = dict(STATE, known_phases=[*STATE["known_phases"], "12"],
                 refactor={"phases": {"12": {"target": "app"}}, "left": []})
    assert "12 phases (8 planned, P9, P10, P11, P12 appended)" \
        in close_out.run_header(state)

def test_the_route_follows_the_repositories_the_state_names():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))
        assert places(slice_dir) == {"For the wrap-up": ["B1"]}
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        assert route_of(slice_dir, "B1") == (
            "card:table", "card request — the fix lives in HelmCharts, which the slice "
                          "did not touch")
        # with no proposal of its own, the document proposes the card the route asks for
        close_out.render_report(slice_dir)
        assert ("```decision id=B1\nproposal: \"Card it for HelmCharts: the fix lives "
                "there, and this slice did not touch it.\"\n```") in report(slice_dir)


# -- init, counts, list ------------------------------------------------------------

def test_init_creates_the_store_once_and_renders_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        code, out, _ = run_cli("init", slice_dir / "close-out.md")
        assert code == 0 and out.startswith("created ")
        assert sorted(p.name for p in slice_dir.iterdir()) == ["close-out.json"]
        assert store(slice_dir) == {"store": 2, "slice": "007_argocd_tools_presync_hook",
                                    "closed": None, "entries": []}
        run_cli("append", slice_dir, *DEFECT)
        assert close_out.init_report(slice_dir) is False
        assert len(store(slice_dir)["entries"]) == 1
        code, out, _ = run_cli("init", slice_dir)
        assert code == 0 and out.startswith("exists ")
        code, _, err = run_cli("list", Path(tmp) / "nowhere")
        assert code == 2 and "not found" in err


def test_counts_live_entries_per_section_and_per_letter_on_one_line():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        assert close_out.counts_line(close_out.entry_counts(slice_dir)) == (
            "to you 0 · card requests 0 · wrap-up 0 · unlabelled 0 · closed 0 · "
            "record 0 "
            "— A 0 · D 0 · E 0 · B 0 · P 0 · T 0 · I 0")
        run_cli("append", slice_dir, *ACTION)
        run_cli("append", slice_dir, *DEFECT)
        run_cli("append", slice_dir, *DEFECT)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))
        close_out.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        close_out.append_entry(slice_dir, "event", "struck", "b", consequence="none")
        close_out.append_entry(slice_dir, "defect", "unlabelled", "b")
        close_out.strike_entry(slice_dir, "B2", "dup")
        close_out.strike_entry(slice_dir, "E2", "dup")
        assert close_out.counts_line(close_out.entry_counts(slice_dir)) == (
            "to you 1 · card requests 0 · wrap-up 1 · unlabelled 1 · closed 1 · "
            "record 1 "
            "— A 1 · D 0 · E 1 · B 3 · P 0 · T 0 · I 0 · 1 entry without a Consequence "
            "line · 2 entries without a Provenance line")
        # what comes to the operator without a proposal: an action entered
        # without one, a risk; a card request has the wrap-up's words as its own
        close_out.append_entry(slice_dir, "action", "Do X", "b", consequence="none",
                               provenance="witnessed — the driver")            # A2
        line = close_out.counts_line(close_out.entry_counts(slice_dir))
        assert line.endswith("line · 1 entry that comes to you without a Proposal line")
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault",
                                                 impact="severe"))              # B5
        restated(slice_dir, "B1")
        close_out.propose_entry(slice_dir, "B1", "wrap-up", "needs a design", mark="card")
        counts = close_out.entry_counts(slice_dir)
        assert counts[close_out.NO_PROPOSAL] == 2
        assert close_out.counts_line(counts).endswith(
            " · 2 entries that come to you without a Proposal line")


def test_an_entry_whose_restatement_gives_the_provenance_is_not_counted_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for headline in ("Do X", "Do Y"):                                   # A1, A2
            close_out.append_entry(slice_dir, "action", headline, "b", consequence="none",
                                   proposal="Do it before the next run.")
        assert close_out.entry_counts(slice_dir)[close_out.NO_PROVENANCE] == 2
        restated(slice_dir, "A1")
        assert close_out.entry_counts(slice_dir)[close_out.NO_PROVENANCE] == 2
        close_out.restate_entry(slice_dir, "A1", WU, "Do X", "b",
                                provenance="witnessed — the wrap-up")
        counts = close_out.entry_counts(slice_dir)
        assert counts[close_out.NO_PROVENANCE] == 1
        assert close_out.counts_line(counts).endswith(" · 1 entry without a Provenance line")
        # the count follows the document: A1 shows the restatement's line, A2 none
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        assert doc.count("**Provenance:**") == 1
        assert "**Provenance:** witnessed — the wrap-up" in doc


def test_list_groups_by_kind_with_consequence_lines_and_struck_entries_marked():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor"))
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="nit"))
        run_cli("append", slice_dir, *IMPROVEMENT)
        close_out.strike_entry(slice_dir, "B2", "duplicate of B1", by="consult 1")
        code, out, _ = run_cli("list", slice_dir)
        assert code == 0
        assert out.strip() == (
            "## action\n(none)\n## decision\n(none)\n## event\n(none)\n## defect\n"
            "B1 — controller: the status line is wrong · minor\n"
            "    Consequence: an operator reads a wrong status\n"
            "~~B2~~ — controller: the status line is wrong · nit — duplicate of B1; "
            "struck by consult 1\n"
            "## prose\n(none)\n## test-gap\n(none)\n## improvement\n"
            "I1 — drop the duplicate helper\n    Consequence: none")
        assert "the body" not in out


def test_show_prints_entries_in_full_by_id_or_every_live_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)                                    # A1
        run_cli("append", slice_dir, *with_flags(DEFECT, severity="minor"))      # B1
        close_out.add_note(slice_dir, "B1", "consult 1", "still true after P4",
                           date="2026-10-01")
        close_out.leave_entry(slice_dir, "B1", "wrap-up", "the path is dead code",
                              date="2026-10-01")
        close_out.append_entry(slice_dir, "event", "resumed", "ok", consequence="none")
        run_cli("append", slice_dir, *DEFECT)                                    # B2
        close_out.strike_entry(slice_dir, "B2", "dup of B1", by="consult 1")
        answer(slice_dir, "A1", answer="do it", by="pvginkel")
        code, out, err = run_cli("show", slice_dir / "close-out.md", "B1", "A1")
        assert code == 0, err
        b1, a1 = out.rstrip("\n").split("\n\n### A1 — ")
        assert b1.startswith(
            "### B1 — controller: the status line is wrong · minor\n\nthe body\n\n"
            "consult 1, 2026-10-01 — still true after P4\n\n"
            "wrap-up, 2026-10-01 — looked and left it: the path is dead code\n\n"
            "**Consequence:** an operator reads a wrong status\n\n**Triage:** defect · ")
        assert b1.endswith(
            "\n**Provenance:** witnessed — code-reviewer, P3 r1\n"
            "**Route:** closed — the wrap-up looked and left it")
        assert "**Proposal:**" not in b1
        assert a1.startswith(
            "controller: the status line is wrong\n\nthe body\n\n"
            "**Proposal:** Do it before the next run: one command.\n\n"
            "**Consequence:** an operator reads a wrong status\n\n"
            "**Triage:** action · shows on an ordinary condition · breaks a flow · silent\n"
            "**Provenance:** witnessed — code-reviewer, P3 r1\n"
            "**Route:** to you — an action\n**Ruling:** answer: do it · by pvginkel")
        # a struck entry by its id: its struck heading, no Route
        code, out, _ = run_cli("show", slice_dir, "B2")
        assert out.startswith("### ~~B2 — controller: the status line is wrong~~ — dup "
                              "of B1; struck by consult 1\n\nthe body\n\n")
        assert "**Route:**" not in out and "**Triage:** defect" in out
        # without an id: every live entry, under its section, in the report's order
        code, out, _ = run_cli("show", slice_dir)
        assert code == 0
        assert re.findall(r"^#{2,3} .*?(?= —|$)", out, re.M) == [
            "## Comes to you", "### A1", "## Closed", "### B1", "## Record", "### E1"]
        assert "ok\n\n**Consequence:** none" in out and "B2" not in out
        code, _, err = run_cli("show", slice_dir, "B9")
        assert code == 2 and "no entry B9" in err


# -- find_by_headline, live_entries ------------------------------------------------

def test_find_by_headline_and_live_entries_on_a_new_store():
    push = "Push HelmCharts by hand when its hold lifts"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        close_out.append_entry(slice_dir, "Outstanding actions", push, "b",
                               consequence="none")
        close_out.append_entry(slice_dir, "Outstanding actions", "Settle V05", "b",
                               consequence="none")
        close_out.append_entry(slice_dir, "Bugs", "presync traceback", "b",
                               consequence="c", severity="minor")
        close_out.append_entry(slice_dir, "Notable events", "resumed", "b",
                               consequence="none")
        close_out.append_entry(slice_dir, "Open questions and rulings", "which", "b",
                               consequence="c")
        close_out.append_entry(slice_dir, "Suggestions", "an idea", "b", consequence="c")
        close_out.strike_entry(slice_dir, "A2", "settled")
        find = close_out.find_by_headline
        assert find(slice_dir, "Outstanding actions", " Push  HelmCharts by hand\nwhen "
                                                      "its hold lifts ") == "A1"
        assert find(slice_dir, "Outstanding actions", "Settle V05") == "A2"   # struck
        assert find(slice_dir, "action", push) == "A1"
        assert find(slice_dir, "Bugs", "presync traceback") == "B1"
        assert find(slice_dir, "Bugs", "presync traceback · minor") == "B1"
        assert find(slice_dir, "Notable events", "resumed") == "E1"
        assert find(slice_dir, "Open questions and rulings", "which") == "D1"
        assert find(slice_dir, "Suggestions", "an idea") == "I1"
        assert find(slice_dir, "Outstanding actions", "Push HelmCharts by hand") is None
        assert find(slice_dir, "Suggestions", push) is None
        live = close_out.live_entries
        assert live(slice_dir, "Outstanding actions") == [("A1", push)]
        assert live(slice_dir, "Bugs") == [("B1", "presync traceback · minor")]
        for section in ("Notable events", "Open questions and rulings", "Suggestions"):
            assert len(live(slice_dir, section)) == 1
        for section in ("Summary", "Nope"):
            try:
                live(slice_dir, section)
                raise AssertionError(f"{section} must raise")
            except ReportError:
                pass


def test_live_ids_are_every_kind_s_unstruck_entries():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        assert close_out.live_ids(slice_dir) == set()
        close_out.append_entry(slice_dir, "test-gap", "no test pins it", "b", consequence="c")
        close_out.append_entry(slice_dir, "improvement", "an idea", "b", consequence="c")
        close_out.append_entry(slice_dir, "event", "resumed", "b", consequence="none")
        close_out.strike_entry(slice_dir, "I1", "a duplicate")
        assert close_out.live_ids(slice_dir) == {"T1", "E1"}


# -- the lock ------------------------------------------------------------------------

def test_two_writers_interleaved_lose_nothing():
    """Every save made slow, so two writers without the lock would overwrite
    each other's work; with it, every append and every note lands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)
        real_save = close_out._save

        def slow_save(d, data):
            time.sleep(0.002)
            real_save(d, data)

        errors: list[BaseException] = []

        def writer(n):
            try:
                for i in range(15):
                    close_out.append_entry(slice_dir, "event", f"w{n} e{i}", "b",
                                           consequence="none")
                    close_out.add_note(slice_dir, "B1", f"w{n}", f"note {i}")
            except BaseException as e:   # noqa: BLE001 — reported below
                errors.append(e)

        close_out._save = slow_save
        try:
            threads = [threading.Thread(target=writer, args=(n,), daemon=True)
                       for n in (1, 2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
            assert not any(t.is_alive() for t in threads), "a writer hung"
        finally:
            close_out._save = real_save
        assert not errors, errors
        data = store(slice_dir)
        headlines = [e["headline"] for e in data["entries"] if e["kind"] == "event"]
        assert sorted(headlines) == sorted(f"w{n} e{i}" for n in (1, 2) for i in range(15))
        ids = [e["id"] for e in data["entries"]]
        assert len(ids) == len(set(ids)) == 31
        assert len(data["entries"][0]["notes"]) == 30


def test_a_filesystem_without_the_lock_still_takes_the_write():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        real = close_out.fcntl.flock

        def refuse(fd, op):
            raise OSError(38, "Function not implemented")

        close_out.fcntl.flock = refuse
        try:
            assert run_cli("append", slice_dir, *DEFECT)[1].strip() == "B1"
        finally:
            close_out.fcntl.flock = real
        assert len(store(slice_dir)["entries"]) == 1


# -- the dispatch line, the verbs, and the docs --------------------------------------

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
            "cannot tell:\n" + close_out.kind_labels_text() + "\n" + close_out.LABEL_PAIRING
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


def test_kind_labels_are_what_append_refuses_without():
    # The block a dispatch carries is rendered from REQUIRED and
    # EVENT_PROBLEM — the tables check_labels refuses from.
    assert close_out.kind_labels_text().splitlines() == [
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
            errors = close_out.check_labels(kind, {}, "none", slice_dir)
            assert errors and line in errors[0], (kind, errors)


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


def _labels_section():
    doc = close_out.CONTRACT_DOC.read_text()
    start = doc.index("\n## The labels\n")
    return doc[start:doc.index("\n## ", start + 1)]


def test_the_contract_and_the_tool_agree_on_every_label_value():
    section = _labels_section()
    ticked = set(re.findall(r"`([^`]+)`", section))
    accepted = {v for values in close_out.LABELS.values() if values for v in values}
    accepted |= set(close_out.KINDS)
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
        if len(cells) == 3 and cells[1] in close_out.KINDS.values():
            named.setdefault("kind", set()).update(first)
            continue
        if len(cells) >= 3 and (first or label):
            if first and (first[0] in close_out.LABELS):
                label = first[0]
            if label:
                named.setdefault(label, set()).update(re.findall(r"`([^`]+)`", cells[1]))
    assert named["kind"] == set(close_out.KINDS)
    for label, values in named.items():
        if label == "kind":
            continue
        allowed = close_out.LABELS[label]
        assert allowed is not None or not values, label
        assert values <= set(allowed or ()), (label, values - set(allowed or ()))
    assert set(named) >= set(close_out.LABELS) - {"repo", "for"} | {"kind"}


def test_the_template_and_the_tool_agree_on_the_sections_and_the_verbs():
    doc = close_out.TEMPLATE_DOC.read_text()
    skeleton = re.search(r"^```markdown\n(# Close-out record.*?)^```", doc,
                         re.S | re.M).group(1)
    assert re.findall(r"^## (.+)$", skeleton, re.M) == list(close_out.RECORD_SECTIONS)
    verbs_doc = doc[doc.index("## The verbs"):]
    in_doc = re.findall(r"^\| `([a-z-]+)` \|", verbs_doc, re.M)
    _, subs = close_out.build_parser()
    assert sorted(in_doc) == sorted(subs)


def test_slice_dir_of_accepts_the_directory_the_report_or_the_store():
    assert close_out.slice_dir_of("/s/007_x") == Path("/s/007_x")
    assert close_out.slice_dir_of("/s/007_x/close-out.md") == Path("/s/007_x")
    assert close_out.slice_dir_of("/s/007_x/close-out.json") == Path("/s/007_x")


def places(slice_dir):
    """The ids in each place of the report that holds any, as the render puts them."""
    data = close_out._read_store(slice_dir)
    return {place: [e["id"] for e, _, _ in items]
            for place, items in close_out._placed(data, slice_dir) if items}


def route_of(slice_dir, eid):
    return close_out.route(entry_of(slice_dir, eid), close_out.touched_repos(slice_dir),
                           close_out.slice_stages(slice_dir))


def test_relabel_for_none_clears_for():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))
        relabel = ("relabel", slice_dir, "B1", "--by", "wrap-up", "--date", "2026-10-14")
        code, out, err = run_cli(*relabel, "--note", "it is this slice's", "--for", "none")
        assert code == 0, err
        assert out.strip() == ("wrap-up, 2026-10-14 — relabelled (for: 012 → —): it is "
                               "this slice's")
        e = entry_of(slice_dir, "B1")
        assert "for" not in e["labels"]
        assert e["notes"][-1]["relabel"] == {"for": ["012", None]}
        assert route_of(slice_dir, "B1")[0] != "wrap-up:fold"
        # nothing left to clear: a relabel that changes nothing
        code, _, err = run_cli(*relabel, "--note", "n", "--for", "NONE")
        assert code == 2 and "changes nothing" in err
        try:
            close_out.relabel_entry(slice_dir, "B1", "w", "n", labels={"for": "none"})
            raise AssertionError("clearing a `for` the entry lacks must raise")
        except ReportError as e:
            assert "changes nothing" in str(e)


def answer(slice_dir, eid, **lines):
    """Pilot's answer lines on one entry, read back as `absorb` reads them."""
    with close_out._writing(slice_dir) as data:
        return close_out._absorb(data, {eid: {"lines": lines}}, "2026-10-30")


def test_a_write_that_fails_leaves_the_store_as_it_was():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        before = _files(slice_dir)
        code, _, err = run_cli("note", slice_dir, "B9", "--by", "op", "--text", "t")
        assert code == 2 and "no entry B9" in err
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, impact="none"))
        assert code == 2
        assert _files(slice_dir) == before


def _every_place(tmp):
    """A slice whose report holds an entry in every place, by every way in."""
    slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
    plan(slice_dir.parent / "051_planned")
    (slice_dir / "state.json").write_text(json.dumps(STATE))
    (slice_dir / "plan.md").write_text(
        "# Plan\n\n### P1 — the hook ✅ DONE 2026-08-14\n\nTarget: app\n\n"
        "### P2 — the docs\n\nTarget: app\n")
    close_out.init_report(slice_dir)
    run_cli("append", slice_dir, *ACTION, "--check", "file .:jobs/nightly.yaml",
            "--due", "push", "--option", "Done", "--option", "Not possible",
            "say why")                                                          # A1
    run_cli("append", slice_dir, *DECISION)                                     # D1
    run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault", impact="severe",
                                             proposal="Card it: it needs a design."))  # B1
    run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))        # B2
    run_cli("append", slice_dir, *with_flags(EASY, body="## the page\n\n```\n# k\n```"))
    restated(slice_dir, "B3", headline="edit the page, on your word",
             body="## the page, as it would be\n\n```\n# k\n```\n\nthe rule that reserves it",
             date="2026-08-14")
    close_out.propose_entry(slice_dir, "B3", "wrap-up", "edit the page; a rule reserves it",
                            date="2026-08-14", mark="word")                     # B3
    run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "77"}))          # B4
    run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "51"}))          # B5
    run_cli("append", slice_dir, *DEFECT)                                       # B6
    close_out.append_entry(slice_dir, "defect", "unlabelled", "b", consequence="c")  # B7
    run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))          # B8
    close_out.append_entry(slice_dir, "event", "resumed", "b", consequence="none")  # E1
    run_cli("append", slice_dir, *EASY)                                         # B9
    close_out.strike_entry(slice_dir, "B9", "fixed", by="wrap-up", commit="abc1234")
    close_out.add_note(slice_dir, "B6", "consult 1", "still true", date="2026-08-14")
    return slice_dir


def test_the_close_out_is_titled_by_the_plans_one_liner():
    """The title and the record's heading say the slice as planned — the
    plan's `# Slice NNN — <what ships>` — not the folder name triage gave
    it, which planning may have moved on from; the folder's words only where
    plan.md has no such line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, name="002_marks_last_line_common_words")
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        close_out.render_report(slice_dir)
        assert "title: Close-out of slice 002 — marks last line common words\n" in \
            report(slice_dir)
        (slice_dir / "plan.md").write_text(
            "# Slice 002 — A word keeps its combining marks, and top leaves common "
            "words out\n\n## Requirements / rulings\n")
        close_out.render_report(slice_dir)
        assert ("title: Close-out of slice 002 — A word keeps its combining marks, and "
                "top leaves common words out\n") in report(slice_dir)
        assert (slice_dir / "close-out-record.md").read_text().startswith(
            "# Close-out record — slice 002 — A word keeps its combining marks, and top "
            "leaves common words out\n")


def test_render_writes_the_asks_as_the_document_pilot_reads():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        said = close_out.render_report(slice_dir, step="T7")
        assert said == "close-out-record.md and close-out.md written: 9 asks"
        doc = report(slice_dir)
        blocks = asks_document.read_back(doc)
        assert {bid: b["kind"] for bid, b in blocks.items()} == {
            "A1": "action", "D1": "decision", "B1": "decision", "B3": "decision",
            "B4": "decision", "B5": "decision", "B2": "decision", "B6": "question",
            "B7": "question"}
        assert all(not b["lines"] for b in blocks.values())
        # what comes to the operator, then the card requests, then what no wrap-up
        # reached, then what nobody routed — each by grade, kind and id
        heads = re.findall(r"^## (.+)$", doc, re.M)
        assert len(heads) == 9
        assert doc.startswith(
            "---\ntitle: Close-out of slice 007 — argocd tools presync hook\n"
            "summary: \"Slice 007's close-out: what is yours to rule or to do, the cards "
            "asked for, what no wrap-up reached and what nobody routed\"\nstep: T7\n---\n")
        # it opens on its first ask; the run's account is the record's
        assert doc.split("---\n\n", 1)[1].startswith("## "), doc
        assert "**The run.**" not in doc and "**What shipped.**" not in doc
        record = (slice_dir / "close-out-record.md").read_text()
        assert "**What shipped.** P1 the hook." in record
        assert "**The wrap-up** fixed B9, a commit each." in record
        # the blocks, each as its kind takes it
        assert ("```action id=A1\noptions:\n  - Done\n  - Not possible: say why\n"
                "check: file .:jobs/nightly.yaml\n```") in doc
        assert ("```decision id=D1\noptions:\n  - Keep it: nothing changes\n"
                "  - Change it: costs a release\nrecommend: Keep it\n```") in doc
        assert "```decision id=B1\nproposal: \"Card it: it needs a design.\"\n```" in doc
        assert ("```decision id=B4\nproposal: Hold it for slice 077, which is not created "
                "yet.\n```") in doc
        assert ("```decision id=B5\nproposal: Add a phase to slice 051's plan, or rule on "
                "its run.\n```") in doc
        assert "```question id=B7\n```" in doc
        # the prose above each block: an action's proposal, the consequence, the
        # provenance; no note, no route, no grade, no labels
        assert ("**Proposal:** Do it before the next run: one command.\n\n**Consequence:** "
                "an operator reads a wrong status\n\n**Provenance:** witnessed — "
                "code-reviewer, P3 r1\n\n```action id=A1") in doc
        assert "still true" not in doc
        # a restated entry's section is its restatement, a heading in its text
        # escaped and one inside a fence left alone
        assert ("## edit the page, on your word\n\n\\## the page, as it would be\n\n```\n"
                "# k\n```\n\nthe rule that reserves it\n\n**Consequence:** an operator "
                "reads a wrong status\n\n**Provenance:** witnessed — code-reviewer, P3 r1"
                "\n\n```decision id=B3\nproposal: edit the page; a rule reserves it\n```"
                ) in doc
        assert "**Not reached.** The table gave this entry to the wrap-up" in doc
        assert "**Unlabelled.** The entry carries no labels" in doc
        assert "**For slice 077**, which no folder holds yet." in doc
        for gone in ("**Route:**", "**Triage:**", "**Disposition:**", " · minor",
                     "**Latest**", "due"):
            assert gone not in doc, gone
        # the document is one Pilot takes: the store it came from has no fault
        assert asks_checks.problems(close_out._document(close_out._read_store(slice_dir),
                                                        slice_dir)) == []
        # the record holds what the document leaves out
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.startswith("# Close-out record — slice 007 — argocd tools presync hook"
                                 "\n\nRun: 2026-08-14 19:49 → 23:53")
        assert re.findall(r"^## (.+)$", record, re.M) == ["Asked", "Closed", "Record"]
        # what the document asks, with the trail its section leaves out: the
        # author's own text where a restatement took its place, every note, the
        # wrap-up's mark
        asked = record[record.index("## Asked"):record.index("## Closed")]
        assert ("### B3 — edit the page, on your word\n\n**As its author wrote it:** "
                "controller: the status line is wrong\n\n\\## the page\n\n```\n# k\n```"
                "\n\n**Consequence:** an operator reads a wrong status") in asked
        assert ("**wrap-up, 2026-08-14.** asks for the operator's word: edit the page; a "
                "rule reserves it") in asked
        assert ("### B6 — controller: the status line is wrong\n\n**consult 1, "
                "2026-08-14.** still true") in asked
        assert "### D1 — " in asked and "### A1 — " in asked
        closed = record[record.index("## Closed"):record.index("## Record")]
        assert "### B8 — controller: the status line is wrong" in closed
        assert "**Route:** closed — it needs a fault" in closed
        assert ("### ~~B9 — controller: the status line is wrong~~ — fixed (abc1234); "
                "struck by wrap-up") in record
        assert "### E1 — resumed" in record
        # rendering again changes nothing
        before = _files(slice_dir)
        close_out.render_report(slice_dir)
        assert _files(slice_dir) == before
        assert store(slice_dir)["step"] == "T7"


def test_a_wrap_up_left_out_of_the_landing_leaves_each_entry_saying_what_it_did():
    """Slice 031 (AIWF-143): the wrap-up fixed five entries, its landing was
    dropped, the store went back to before it, and each read "Not reached…
    nobody has looked at it since its author". The run loop notes on each
    entry the wrap-up was given what it did there and why it was left out,
    and the document says so in place of that lead."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        before = (slice_dir / "close-out.json").read_text()
        waits = [e["id"] for e, _ in close_out.worklist(slice_dir)]
        # what the wrap-up did: B6 fixed in a commit, B1 looked at; D1 untouched
        close_out.strike_entry(slice_dir, "B6", "Fixed in KubeCoder c0ffee1: the line",
                               by="wrap-up", commit="c0ffee1", date="2026-08-14")
        close_out.leave_entry(slice_dir, "B1", "wrap-up", "Vetted. The claim holds.",
                              date="2026-08-14")
        left = store(slice_dir)
        # the store taken back
        (slice_dir / "close-out.json").write_text(before)
        reason = ("the doc gate is red with its commits on two runs and green without "
                  "them (output in doc_gate_r2.log)")
        noted = close_out.wrap_up_dropped(slice_dir, ["B1", "B6", "D1", "E9"], left, reason,
                                          "phase/007-wrap-up", date="2026-08-15")
        assert noted == ["B1", "B6", "D1"], "an id in neither store is passed over"
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        assert "Not reached" not in doc
        assert ("**Reached, not landed.** The table gave this entry to the wrap-up (fix "
                "within its bar, or ask for a card). The wrap-up reached this entry and "
                "fixed it in `c0ffee1`, and was left out of the landing: the doc gate is "
                "red with its commits on two runs and green without them (output in "
                "doc_gate_r2.log). What it committed stays on `phase/007-wrap-up`, "
                "unmerged, and the entry is back as it stood before the wrap-up.\n\n"
                "In its words: Fixed in KubeCoder c0ffee1: the line\n\nthe body") in doc
        assert ("**Reached, not landed.** The wrap-up reached this entry and looked at "
                "it, and was left out of the landing: the doc gate is red with its "
                "commits on two runs and green without them (output in doc_gate_r2.log)."
                " The entry is back as it stood before the wrap-up.\n\nIn its words: "
                "Vetted. The claim holds.\n\nthe body") in doc
        assert ("**Not landed.** The wrap-up left no mark on this entry before it was "
                "left out of the landing: the doc gate is red") in doc
        # the record keeps it as the run loop's note
        record = (slice_dir / "close-out-record.md").read_text()
        assert ("**the run loop, 2026-08-15.** The wrap-up reached this entry and fixed "
                "it in `c0ffee1`") in record
        # a history note: nobody's finding, so nothing waits that did not before
        assert [e["id"] for e, _ in close_out.worklist(slice_dir)] == waits
        assert entry_of(slice_dir, "B6")["notes"][-1]["history"] == close_out.DROPPED


def test_a_left_out_wrap_up_is_noted_on_every_entry_it_changed_given_it_or_not():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for _ in range(3):
            run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))   # B5, B6, B7
        assert not {"B5", "B6", "B7"} & {e["id"] for e, _ in close_out.worklist(slice_dir)}
        before = (slice_dir / "close-out.json").read_text()
        close_out.strike_entry(slice_dir, "B5", "resolved by P4", by=WU)
        close_out.relabel_entry(slice_dir, "B6", WU, "it is one edit",
                                labels={"fix": "one-edit"})
        _clear(slice_dir, "B2", "push", "nothing of it is new")
        assert _amend(slice_dir, "A1", "--check", "env STAGE_KEY")[0] == 0
        run_cli("append", slice_dir, *DEFECT)                                    # B8, its own
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(before)
        assert close_out.wrap_up_dropped(slice_dir, ["B4", "B1"], left, "it timed out") == \
            ["B4", "B1", "B2", "A1", "B5", "B6"]
        notes = {e["id"]: e["notes"] for e in store(slice_dir)["entries"]}
        assert notes["B3"] == notes["B7"] == notes["I1"] == []
        for eid, did in (("B5", "struck it"), ("B6", "relabelled it (fix: design → one-edit)"),
                         ("B2", "cleared it for the push"), ("A1", "amended it")):
            note, = notes[eid]
            assert note["history"] == close_out.DROPPED and note["reached"], eid
            assert note["text"][0].startswith(f"The wrap-up reached this entry and {did}, and "
                                              "was left out"), (eid, note["text"])
        assert "In its words: nothing of it is new" in notes["B2"][0]["text"]
        assert not notes["B4"][0]["reached"] and not notes["B1"][0]["reached"]
        # what it cleared is owed again, and the note says that it had
        assert notes["B2"][0]["cleared"] == ["push"]
        assert not any("cleared" in notes[eid][0] for eid in ("B4", "B5", "B6", "A1"))
        assert "B2" in _ids(close_out.owed_before_push(slice_dir))


def test_render_leaves_a_written_back_document_and_removes_one_left_with_no_ask():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        assert close_out.render_report(slice_dir) == \
            "close-out-record.md written; nothing to ask, so no close-out.md"
        assert not (slice_dir / "close-out.md").exists()
        run_cli("append", slice_dir, *ACTION)
        close_out.render_report(slice_dir)
        assert (slice_dir / "close-out.md").exists()
        close_out.strike_entry(slice_dir, "A1", "done after all")
        close_out.render_report(slice_dir)
        assert not (slice_dir / "close-out.md").exists()
        run_cli("append", slice_dir, *ACTION)                                    # A2
        close_out.render_report(slice_dir)
        written = report(slice_dir).replace("```action id=A2\n",
                                            "```action id=A2\ndone: 2026-10-30T12:00:00Z\n")
        (slice_dir / "close-out.md").write_text(written)
        run_cli("append", slice_dir, *DEFECT)
        assert close_out.render_report(slice_dir) == (
            "close-out-record.md written; close-out.md left as Pilot wrote it back "
            "(answers on A2): `absorb` reads it")
        assert report(slice_dir) == written
        # a store Pilot would refuse is refused, naming the entry, the record written
        data = store(slice_dir)
        data["entries"][-1]["headline"] = "ends in a mark #"
        (slice_dir / "close-out.json").write_text(json.dumps(data))
        (slice_dir / "close-out.md").unlink()
        try:
            close_out.render_report(slice_dir)
            raise AssertionError("a heading Pilot reads otherwise must raise")
        except ReportError as e:
            assert "ask B1: the headline ends in `#`" in str(e) and "`amend`" in str(e)


def _answered(slice_dir, **answers):
    """close-out.md with Pilot's answer lines written into the blocks named."""
    text = report(slice_dir)
    for bid, lines in answers.items():
        at = re.search(rf"^```\w+ id={bid}\n", text, re.M).end()
        end = text.index("```", at)
        text = text[:end] + lines + text[end:]
    (slice_dir / "close-out.md").write_text(text)


def test_absorb_reads_the_answers_back_into_rulings_the_continuation_carries_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _every_place(tmp)
        close_out.render_report(slice_dir)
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
        assert "B2" not in [e["id"] for e, _ in close_out.worklist(slice_dir)]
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
        close_out.rule_entry(slice_dir, "D1", "kept the design open", commit=pushed)
        close_out.rule_entry(slice_dir, "B2", "carded as KC-12")
        assert entry_of(slice_dir, "D1")["strike"] == {
            "reason": "kept the design open", "by": "the operator's ruling",
            "date": close_out._today(), "commit": pushed}
        # a second rule replaces what was done, and the strike the rule wrote with it
        today = close_out._today()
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
        close_out.rule_entry(slice_dir, "A1", "created by hand, then renamed")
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
        n, stay = close_out.close_report(slice_dir, by="run-slice", date="2026-10-30")
        assert (n, stay) == (0, [])
        assert store(slice_dir)["closed"] == {"date": "2026-10-30", "by": "run-slice"}
        # the final render writes the record under the answered asks, verbatim
        close_out.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "\n\nClosed: 2026-10-30 — by run-slice\n\n## Ruled\n" in record
        ruled = record[record.index("## Ruled"):record.index("## Record")]
        assert re.findall(r"^### ~~(\w+)", ruled, re.M) == ["A1", "B1", "B2", "B4", "D1"]
        assert ("**Ruling:** answer: Change it · by pvginkel via app · at "
                "2026-10-30T12:00:00Z — kept the design open") in ruled
        assert "**Ruling:** answer: deferred · to: T9 · chosen by Pilot" in ruled
        assert "## Asked" not in record


# -- rule --commit: a commit the upstream holds ------------------------------------

def _bare(tmp, name="remote.git"):
    """A bare repository under `tmp`, its branch main: the remote."""
    remote = Path(tmp) / name
    git(tmp, "init", "-q", "--bare", "-b", "main", str(remote))
    return remote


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


def _ruled_slice(tmp, n):
    """A slice whose actions A1..An are each answered `later` by the
    operator and read back: rulings the continuation records what it did
    on."""
    slice_dir = make_slice(tmp)
    close_out.init_report(slice_dir)
    for i in range(1, n + 1):
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(ACTION, headline=f"controller: action {i}"))
        assert code == 0, err
    close_out.render_report(slice_dir)
    _answered(slice_dir, **{f"A{i}": "answer: later\nby: op\n" for i in range(1, n + 1)})
    assert close_out.absorb_report(slice_dir) == [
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
        close_out.strike_entry(slice_dir, "A2", "fixed", by="wrap-up")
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
            "reason": "fixed", "by": "wrap-up", "date": close_out._today(),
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
            close_out.rule_entry(slice_dir, "A1", "fixed", commit="--all")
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
        close_out.rule_entry(slice_dir, "A3", "fixed", commit=in_spec)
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
        close_out.strike_entry(slice_dir, "A2", "fixed", by="wrap-up", commit=first,
                               date="2026-11-01")
        close_out.rule_entry(slice_dir, "A2", "fixed it")
        # the commit the strike holds is not checked again: no git runs for it
        nowhere = Path(tmp) / "nowhere"
        _rule_refused(slice_dir, "A1", first, "rule changes nothing on A1: it records "
                      f"that done already — fixed in {first}", repo=nowhere)
        close_out.rule_entry(slice_dir, "A2", "fixed it, and its test", commit=first,
                             repo=nowhere)
        assert entry_of(slice_dir, "A2")["notes"][-1]["text"] == [
            "what was done replaced — was: fixed it"]
        # a new commit is checked as a first one is
        again = _commit(spec, "again.txt")
        _rule_refused(slice_dir, "A1", again, f"{again} is not on origin/main")
        git(spec, "push", "-q")
        today = close_out._today()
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
        close_out.rule_entry(slice_dir, "A2", "fixed it, and its test", commit=again)
        a2 = entry_of(slice_dir, "A2")
        assert a2["ruling"]["did"] == "fixed it, and its test"
        assert a2["strike"] == {"reason": "fixed", "by": "wrap-up", "date": "2026-11-01",
                                "commit": again}
        assert a2["notes"][-1]["text"] == [
            f"what was done replaced — was: fixed it, and its test ({first})"]


def test_closing_the_report_keeps_why_the_table_closed_an_entry():
    """A report with nothing to ask is closed at once, and an entry the
    table closed keeps the route its labels took in its strike's reason,
    which the record shows: once struck, no route is computed for it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))           # B1
        close_out.append_entry(slice_dir, "event", "resumed", "b", consequence="none")  # E1
        assert close_out.route(entry_of(slice_dir, "B1"))[0] == "closed:fault"
        assert close_out.close_report(slice_dir, by="run-slice", date="2026-10-31") == (2, [])
        assert entry_of(slice_dir, "B1")["strike"]["reason"] == (
            "closed with the report, 2026-10-31, as the table routed it: it needs a fault")
        assert entry_of(slice_dir, "E1")["strike"]["reason"] == (
            "closed with the report, 2026-10-31")
        close_out.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "as the table routed it: it needs a fault; struck by run-slice" in record


def test_absorb_refuses_a_document_not_the_stores_and_an_undo_reopens_the_ask():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *ACTION)
        code, _, err = run_cli("absorb", slice_dir)
        assert code == 2 and "close-out.md cannot be read" in err
        close_out.render_report(slice_dir)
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
        assert close_out.absorb_report(slice_dir) == ["A1  answered by op: later"]
        (slice_dir / "close-out.md").write_text(text)
        assert close_out.absorb_report(slice_dir) == ["A1  open"]
        assert entry_of(slice_dir, "A1")["ruling"] is None


def test_owed_before_push_and_before_the_test_phase_read_the_due_an_author_set():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "verification.json").write_text(json.dumps(
            {"items": [{"id": "V01"}, {"id": "V15"}]}))
        close_out.init_report(slice_dir)
        plain = with_flags(DEFECT, area="plain")
        run_cli("append", slice_dir, *with_flags(plain, due="push"))               # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, kind="prose", area=None,
                                                 due="test",
                                                 headline="V15 is worded against D2, "
                                                          "and V1 too"))          # P1
        run_cli("append", slice_dir, *with_flags(plain, due="test",
                                                 headline="no criterion named"))  # B2
        run_cli("append", slice_dir, *with_flags(DEFECT, due="push"))             # B3
        run_cli("append", slice_dir, *with_flags(plain, proposal="Fix it before the "
                                                                 "push."))        # B4
        # due before the push whatever the kind, an improvement too
        run_cli("append", slice_dir, *with_flags(IMPROVEMENT, due="push"))        # I1
        push = [(e["id"], r) for e, r in close_out.owed_before_push(slice_dir)]
        due = "due before the push"
        assert push == [("B1", [due]), ("B3", [due, "its area is sensitive"]),
                        ("I1", [due])]
        test = [(e["id"], r) for e, r in close_out.owed_before_test(slice_dir)]
        assert test == [("B2", ["due before acceptance"]), ("P1", ["V01", "V15"])]
        close_out.strike_entry(slice_dir, "B1", "fixed")
        assert [e["id"] for e, _ in close_out.owed_before_push(slice_dir)] == ["B3", "I1"]


def test_the_record_show_and_document_escape_an_authors_less_than_outside_code():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        code, _, err = run_cli("append", slice_dir, *with_flags(
            ACTION, headline="controller: the <time> line is wrong",
            body="It shows `<time>` raw and <time> after.",
            proposal="Fix the <time> line: `fmt(<time>)`."))
        assert code == 0, err
        code, _, err = run_cli(
            "append", slice_dir,
            *with_flags(ACTION, kind="decision", proposal=None,
                        headline="which <tag> the line keeps"),
            "--option", "Keep <it>", "nothing changes", "--option", "Change it",
            "costs a release", "--recommend", "Keep <it>")
        assert code == 0, err
        close_out.render_report(slice_dir)
        record = (slice_dir / "close-out-record.md").read_text()
        assert "A1 — controller: the \\<time> line is wrong" in record
        assert "D1 — which \\<tag> the line keeps" in record
        assert "Run: \\<not yet stamped>" in record
        assert "<" not in record.replace("\\<", "")
        document = report(slice_dir)
        for line in ("## controller: the \\<time> line is wrong",
                     "It shows `<time>` raw and \\<time> after.",
                     "**Proposal:** Fix the \\<time> line: `fmt(<time>)`.",
                     "## which \\<tag> the line keeps",
                     "  - Keep <it>: nothing changes", "recommend: Keep <it>"):
            assert f"\n{line}\n" in document, line
        shown = close_out.show_view(slice_dir, ["A1", "D1"])
        assert "It shows `<time>` raw and \\<time> after." in shown
        assert "- **Keep \\<it>** (recommended): nothing changes" in shown


# -- the fixes pass: `fix-now`, `worklist --fixes`, the driver's record ---------

# Pilot's note on its ruling of a word request it accepts on the operator's
# standing word (PilotAppSpecs slice 065, P1).
PILOT_NOTE = ("A correction of design/engine-and-sync.md to what was built, which your "
              "standing word lets Pilot accept.")


def _fix_slice(tmp):
    """B1 unruled; B2 and B3 agreed to by the operator; B4 agreed to and
    carried out; B5 a request for the operator's word Pilot agreed to, its
    note citing the operator's standing word, B6 one the operator agreed to;
    B7 deferred."""
    slice_dir = make_slice(tmp)
    close_out.init_report(slice_dir)
    for i in range(1, 8):
        code, _, err = run_cli("append", slice_dir, *with_flags(
            EASY, headline=f"controller: defect {i}", proposal=f"fix now: correct {i}"))
        assert code == 0, err
    for eid in ("B5", "B6"):
        restated(slice_dir, eid, headline="say it syncs on start", body=WORD)
        close_out.propose_entry(slice_dir, eid, WU, "edit the page on your word",
                                mark="word")
    for eid in ("B2", "B3", "B4", "B6"):
        answer(slice_dir, eid, answer="Agree", by="pvginkel")
    answer(slice_dir, "B5", answer="Agree", by="agent", note=PILOT_NOTE)
    answer(slice_dir, "B7", answer="deferred", to="P-12", by="agent")
    close_out.rule_entry(slice_dir, "B4", "fixed by hand")
    return slice_dir


def test_fix_now_marks_a_ruled_entry_and_refuses_what_is_not_the_passs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        for eid, needle in (("B1", "B1 holds no ruling"),
                            ("B4", "B4's ruling is carried out already: fixed by hand"),
                            ("B5", "Pilot chose its ruling: that edit is made on the "
                                   "operator's own word alone"),
                            ("B7", "B7 is struck")):
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice")
            assert code == 2 and not out and needle in err, (eid, err)
            assert _files(slice_dir) == before
        code, out, err = run_cli("fix-now", slice_dir, "B2", "--by", "run-slice",
                                 "--change", "say 'ready' — the operator's words",
                                 "--date", "2026-11-15")
        assert code == 0, err
        assert out.strip() == ("B2: fix now, marked by run-slice, 2026-11-15 — the "
                               "ruled change: say 'ready' — the operator's words")
        assert entry_of(slice_dir, "B2")["fix_now"] == {
            "by": "run-slice", "date": "2026-11-15",
            "change": "say 'ready' — the operator's words"}
        # the operator's own word on a word request makes it
        assert run_cli("fix-now", slice_dir, "B6", "--by", "run-slice")[0] == 0
        # a second mark replaces the first, kept as history
        assert run_cli("fix-now", slice_dir, "B2", "--by", "run-slice",
                       "--date", "2026-11-16")[0] == 0
        b2 = entry_of(slice_dir, "B2")
        assert b2["fix_now"] == {"by": "run-slice", "date": "2026-11-16"}
        assert b2["notes"][-1]["history"] == close_out.FIX_NOW_HISTORY
        assert "say 'ready'" in b2["notes"][-1]["text"][0]
        # show and the record carry the mark
        assert "**Fix now:** marked by run-slice, 2026-11-16" in close_out.show_view(
            slice_dir, ["B2"])


def test_fix_now_standing_takes_pilots_ruling_on_the_operators_standing_word():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        # neither way given, Pilot's ruling of a word request is refused, naming both
        code, _, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice")
        assert code == 2 and "with --standing" in err \
            and "--word asks/<n>-<slug>.md#<block>" in err, err
        # the words quoted from Pilot's note, spaced as the continuation passes them
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--standing", " your  standing word\nlets Pilot accept",
                                 "--date", "2026-11-20")
        assert code == 0, err
        said = ("marked by run-slice, 2026-11-20 — on the operator's standing word, as "
                "Pilot's note says: \"your standing word lets Pilot accept\"")
        assert out.strip() == f"B5: fix now, {said}"
        b5 = entry_of(slice_dir, "B5")
        assert b5["fix_now"] == {"by": "run-slice", "date": "2026-11-20",
                                 "standing": "your standing word lets Pilot accept"}
        assert f"**Fix now:** {said}" in close_out.show_view(slice_dir, ["B5"])
        close_out.render_report(slice_dir)
        record = (slice_dir / close_out.RECORD_NAME).read_text()
        assert f"**Fix now:** {said}" in record
        assert "B5" in [e["id"] for e, _ in close_out.fixes_worklist(slice_dir)]
        # with the ruled change, the mark says both
        close_out.fix_now_entry(slice_dir, "B5", "run-slice", change="say it syncs",
                                standing="your standing word", date="2026-11-20")
        assert close_out._fix_now_text(entry_of(slice_dir, "B5")["fix_now"]).endswith(
            "as Pilot's note says: \"your standing word\" — the ruled change: say it syncs")
        # it stays Pilot's ruling, chosen on the word it was given: signed so
        close_out.rule_entry(slice_dir, "B5", "corrected the record")
        assert entry_of(slice_dir, "B5")["strike"]["by"] == close_out.PILOT_RULED_BY


def test_fix_now_standing_is_refused_off_pilots_note_and_off_a_pilot_word_ruling():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        # B3, ruled by Pilot with the same note, is no word request
        answer(slice_dir, "B3", answer="Agree", by="agent", note=PILOT_NOTE)
        refusals = (
            ("B5", "your standing word lets Pilot decide",
             "the words of --standing are not in Pilot's note on B5: the standing word is "
             "quoted from Pilot's note"),
            ("B5", "  ", "--standing is empty"),
            ("B6", "your standing word", "--standing is for Pilot's ruling of a request "
             "for the operator's word, and B6's ruling is not one: it would record a "
             "standing word nobody needed"),
            ("B3", "your standing word", "and B3's ruling is not one"),
            ("B1", "your standing word", "B1 holds no ruling"),
        )
        for eid, words, needle in refusals:
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--standing", words)
            assert code == 2 and not out and needle in err, (eid, err)
            assert _files(slice_dir) == before
        # Pilot's ruling with no note cites no standing word
        answer(slice_dir, "B5", answer="Agree", by="agent")
        before = _files(slice_dir)
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--standing", "your standing word")
        assert code == 2 and not out, err
        assert "Pilot's ruling of B5 has no note" in err and "--word" in err, err
        assert _files(slice_dir) == before


def _word_document(slice_dir, **answers):
    """A later asks document under the slice folder, written by asks.py — its
    decisions D1–D4 — with the answer lines Pilot writes back into the
    blocks named. Returns the document's path."""
    asks = close_out.asks
    path = asks.create(slice_dir, "record-corrections", "Record corrections",
                       summary="The design records the edits correct")
    with asks.editing(path) as data:
        for i in range(1, 5):
            asks.append(data, "decision", f"Correct design record {i}",
                        "The record says what was not built.",
                        proposal=f"Correct record {i} to what was built.")
    doc = asks.render_file(path)
    lines = doc.read_text().split("\n")
    for bid, said in answers.items():
        close = lines.index("```", lines.index(f"```decision id={bid}") + 1)
        lines[close:close] = said
    doc.write_text("\n".join(lines))
    return doc


def test_fix_now_word_takes_the_operators_own_answer_from_a_later_asks_document():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        doc = _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel",
                                            "at: 2026-11-21T10:00:00Z"])
        assert doc == slice_dir / "asks" / "1-record-corrections.md"
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--word", "./asks/1-record-corrections.md#D1",
                                 "--date", "2026-11-21")
        assert code == 0, err
        said = ("marked by run-slice, 2026-11-21 — on the operator's answer to "
                "asks/1-record-corrections.md#D1: Agree, by pvginkel")
        assert out.strip() == f"B5: fix now, {said}"
        assert entry_of(slice_dir, "B5")["fix_now"] == {
            "by": "run-slice", "date": "2026-11-21",
            "word": {"ask": "asks/1-record-corrections.md#D1", "answer": "Agree",
                     "by": "pvginkel", "at": "2026-11-21T10:00:00Z"}}
        assert f"**Fix now:** {said}" in close_out.show_view(slice_dir, ["B5"])
        assert "B5" in [e["id"] for e, _ in close_out.fixes_worklist(slice_dir)]
        # what the fix is made on is the operator's own answer: the strike says so
        close_out.fixes_landed(slice_dir, "B5", "corrected the record")
        assert entry_of(slice_dir, "B5")["strike"]["by"] == close_out.RULED_BY
        # any ruled entry takes it, beside the ruled change; a mark it replaces is
        # history
        close_out.fix_now_entry(slice_dir, "B2", "run-slice", date="2026-11-20")
        close_out.fix_now_entry(slice_dir, "B2", "run-slice", change="say 'ready'",
                                word="asks/1-record-corrections.md#D1", date="2026-11-21")
        b2 = entry_of(slice_dir, "B2")
        assert b2["fix_now"]["word"]["ask"] == "asks/1-record-corrections.md#D1"
        assert close_out._fix_now_text(b2["fix_now"]).endswith(
            "#D1: Agree, by pvginkel — the ruled change: say 'ready'")
        assert b2["notes"][-1]["text"] == [
            "fix now replaced — was: marked by run-slice, 2026-11-20"]


def test_fix_now_word_is_refused_on_anything_but_a_persons_answer_in_an_asks_block():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel"],
                       D2=["answer: Agree", "by: agent"], D3=["answer: Agree"])
        (slice_dir / "asks" / "2-broken.md").write_text("```decision id=D1\nanswer: x\n")
        doc = "asks/1-record-corrections.md"
        refusals = (
            (f"{doc}#D2", "asks/1-record-corrections.md#D2 is answered with by: agent, "
                          "which is Pilot's answer, and the entry asks for the operator's "
                          "word"),
            (f"{doc}#D3", "#D3 is answered with no `by`, which is Pilot's answer"),
            (f"{doc}#D4", "#D4 holds no answer"),
            (f"{doc}#D9", "the document holds no block D9 (it holds D1, D2, D3, D4)"),
            (doc, "names no block"),
            (f"{doc}#", "names no block"),
            ("asks/1-record-corrections.json#D1", "names no asks document"),
            ("close-out.md#B5", "is not in the slice's asks/ folder"),
            ("asks/../close-out.md#B5", "is not in the slice's asks/ folder"),
            ("asks/9-missing.md#D1", "asks/9-missing.md#D1: the document cannot be read"),
            ("asks/2-broken.md#D1", "asks/2-broken.md#D1: the document cannot be read back"),
        )
        for ref, needle in refusals:
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                     "--word", ref)
            assert code == 2 and not out and needle in err, (ref, err)
            assert _files(slice_dir) == before
        # the existing refusals stand before the document is read
        code, _, err = run_cli("fix-now", slice_dir, "B7", "--by", "run-slice",
                               "--word", f"{doc}#D1")
        assert code == 2 and "B7 is struck" in err, err
        # the two ways together are refused, by the parser and by the function
        before = _files(slice_dir)
        code, out, err = run_cli("fix-now", slice_dir, "B5", "--by", "run-slice",
                                 "--word", f"{doc}#D1", "--standing", "your standing word")
        assert code == 2 and not out and "not allowed with argument" in err, err
        try:
            close_out.fix_now_entry(slice_dir, "B5", "run-slice", word=f"{doc}#D1",
                                    standing="your standing word")
            raise AssertionError("--standing with --word must raise")
        except ReportError as e:
            assert "--standing or --word, not both" in str(e)
        assert _files(slice_dir) == before


def test_fix_now_word_rules_an_entry_answered_in_a_later_document():
    """An entry the fixes pass entered is in no close-out.md: its second
    document's answer is its ruling, and the fix goes the road of one ruled in
    the close-out."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        said = {"answer": "Agree", "by": "pvginkel", "at": "2026-11-21T10:00:00Z",
                "note": "the footer too", "via": "app"}
        _word_document(slice_dir, D1=[f"{key}: {value}" for key, value in said.items()],
                       D2=['answer: "Fix now: say it in the footer"', "by: pvginkel"])
        doc = "asks/1-record-corrections.md"
        for eid, block in (("B1", "D1"), ("B8", "D2"), ("B9", "D1")):
            if eid != "B1":
                assert run_cli("append", slice_dir, *with_flags(
                    EASY, proposal="fix now: correct it"))[1].strip().startswith(eid)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--word", f"{doc}#{block}", "--date", "2026-11-21")
            assert code == 0, err
            assert f"on the operator's answer to {doc}#{block}" in out
        b1 = entry_of(slice_dir, "B1")
        assert b1["ruling"] == {"answer_lines": said, "did": None, "date": "2026-11-21"}
        assert b1["fix_now"]["word"] == {"ask": f"{doc}#D1", "answer": "Agree",
                                         "by": "pvginkel", "at": "2026-11-21T10:00:00Z"}
        assert entry_of(slice_dir, "B8")["ruling"]["answer_lines"] == {
            "answer": "Fix now: say it in the footer", "by": "pvginkel"}
        # the shape is the one `absorb` gives a ruling
        answer(slice_dir, "B2", **said)
        assert {**entry_of(slice_dir, "B2")["ruling"], "date": "2026-11-21"} == b1["ruling"]
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert code == 0 and out.startswith("3 entries are ruled fix now\nB1 · fix now — as "
                                            "the proposal the ruling agreed to says: fix "
                                            "now: correct 1\n"), out
        assert ("    Ruling: answer: Agree · note: the footer too · by pvginkel via app · at "
                "2026-11-21T10:00:00Z") in out.splitlines()

        # landed: ruled done, and struck on the operator's word
        close_out.fixes_landed(slice_dir, "B1", "fixed in the fixes pass", date="2026-11-22")
        b1 = entry_of(slice_dir, "B1")
        assert b1["ruling"] == {"answer_lines": said, "did": "fixed in the fixes pass",
                                "date": "2026-11-21"}
        assert b1["strike"] == {"reason": "fixed in the fixes pass",
                                "by": close_out.RULED_BY, "date": "2026-11-22",
                                "commit": None}
        # not landed: a card request, its ruling open until the card is recorded
        close_out.fixes_card(slice_dir, "B8", "the gate went red")
        b8 = entry_of(slice_dir, "B8")
        assert close_out.route(b8)[0] == "card:wrap-up" and not b8["strike"]
        assert b8["ruling"]["did"] is None
        for eid in ("B2", "B3", "B5", "B6", "B9"):
            close_out.rule_entry(slice_dir, eid, "done")
        code, out, _ = run_cli("close", slice_dir)
        assert code == 0 and "stays open over B8, ruled and not carried out" in out, out
        code, _, err = run_cli("rule", slice_dir, "B8", "--did", "carded as X-1")
        assert code == 0, err
        b8 = entry_of(slice_dir, "B8")
        assert b8["strike"]["reason"] == "carded as X-1"
        assert b8["strike"]["by"] == close_out.RULED_BY
        assert close_out.entry_fate(b8) == "carded"


def test_pilots_answer_in_a_later_document_rules_a_fix_as_it_does_in_the_first():
    """A ruling delegated to it, on an entry of the fixes pass's own: it was
    refused, and nothing else could mark it (blocking 7 of the review of W6's
    fixes). Everything it produces is said to be Pilot's. A request for the
    operator's word is made on theirs alone still."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: agent",
                                      "at: 2026-11-21T10:00:00Z"],
                       D2=["answer: Agree"])
        doc = "asks/1-record-corrections.md"
        for eid, block in (("B1", "D1"), ("B8", "D2")):
            if eid == "B8":
                run_cli("append", slice_dir, *with_flags(EASY, proposal="fix now: it"))
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     "--word", f"{doc}#{block}")
            assert code == 0, err
            assert f"on Pilot's answer to {doc}#{block}: Agree, by agent" in out
            assert eid in [e["id"] for e, _ in close_out.fixes_worklist(slice_dir)]
            assert "chosen by Pilot; the operator did not decide this" in \
                close_out.show_view(slice_dir, [eid])
            close_out.fixes_landed(slice_dir, eid, "fixed in the fixes pass")
            assert entry_of(slice_dir, eid)["strike"]["by"] == close_out.PILOT_RULED_BY
        # one the pass's session brought for the operator's word, unruled yet
        run_cli("append", slice_dir, *EASY)                                      # B9
        restated(slice_dir, "B9")
        close_out.propose_entry(slice_dir, "B9", WU, WORD, mark="word")
        before = _files(slice_dir)
        code, _, err = run_cli("fix-now", slice_dir, "B9", "--by", "run-slice",
                               "--word", f"{doc}#D1")
        assert code == 2 and "the entry asks for the operator's word" in err, err
        assert _files(slice_dir) == before


def test_fix_now_word_rules_no_entry_on_an_answer_that_is_none_to_a_fix():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        _word_document(slice_dir, D1=["answer: Agree", "by: pvginkel"])
        asks = close_out.asks
        later = asks.create(slice_dir, "closed", "Closed in the document", summary="Two")
        with asks.editing(later) as data:
            for i in (1, 2):
                asks.append(data, "decision", f"Decide {i}", "b", proposal="fix now: it")
        closed = asks.render_file(later)
        text = closed.read_text()
        for bid, said in (("D1", "answer: deferred\nto: P-12\nby: pvginkel"),
                          ("D2", "answer: Agree\nby: pvginkel\ndone: 2026-11-21T10:00:00Z")):
            head, fence, rest = text.partition(f"```decision id={bid}\n")
            text = head + fence + rest.replace("```", f"{said}\n```", 1)
        closed.write_text(text)
        run_cli("append", slice_dir, *EASY)                                      # B8
        close_out.strike_entry(slice_dir, "B8", "fixed by hand", by="op")
        doc = "asks/1-record-corrections.md"
        for eid, ref, needle in (
                ("B1", f"{doc}#D4", "#D4 holds no answer"),
                ("B1", "asks/2-closed.md#D1", "asks/2-closed.md#D1 is deferred to P-12 by "
                                              "pvginkel, which rules no fix"),
                ("B1", "asks/2-closed.md#D2", "is done by pvginkel, which rules no fix"),
                ("B8", f"{doc}#D1", "B8 is struck"),
                ("B1", None, "B1 holds no ruling: only a ruling makes a fix now, and `absorb` "
                             "reads the answers of close-out.md back first. An entry the "
                             "operator answered in a later document is marked with --word "
                             "asks/<n>-<slug>.md#<block>")):
            before = _files(slice_dir)
            code, out, err = run_cli("fix-now", slice_dir, eid, "--by", "run-slice",
                                     *(("--word", ref) if ref else ()))
            assert code == 2 and not out and needle in err, (eid, ref, err)
            assert _files(slice_dir) == before


def test_unasked_leaves_out_what_the_operator_cleared_for_the_push():
    """The pass stopped on it and they answered `Go on`: it is read, and ruled
    on. An agent's clearing is no word of theirs, and an amended entry says
    what they have not read."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owing_report(tmp)
        for _ in range(3):
            run_cli("append", slice_dir, *DEFECT)                             # B5–B7
        known = ["A1", "B1", "B2", "B3", "I1"]

        def asked():
            return [e["id"] for e in close_out.unasked(slice_dir, known)]
        assert asked() == ["B4", "B5", "B6", "B7"]
        for eid, by in (("B5", "run-slice"), ("B6", WU), ("B7", "run-slice")):
            code, _, err = run_cli("note", slice_dir, eid, "--by", by, "--clears", "push",
                                   "--text", "the operator: 'they are public'")
            assert code == 0, err
        assert asked() == ["B4", "B6"]
        assert _amend(slice_dir, "B7", "--consequence", "a token is published")[0] == 0
        assert asked() == ["B4", "B6", "B7"]
        # the agent's word after theirs is the one that stands
        close_out.add_note(slice_dir, "B5", WU, "it does", unsettled="push")
        assert asked() == ["B4", "B5", "B6", "B7"]


def test_worklist_fixes_names_what_the_pass_takes_and_the_plain_worklist_never():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _fix_slice(tmp)
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert (code, out.strip()) == (0, "nothing is ruled fix now")
        close_out.fix_now_entry(slice_dir, "B2", "run-slice", change="say 'ready'")
        close_out.fix_now_entry(slice_dir, "B3", "run-slice")
        close_out.append_entry(slice_dir, "event", "The wrap-up was left out", "b",
                               consequence="its fixes stay on branches",
                               proposal="fix now: land the wrap-up's branches")
        close_out.set_left_out(slice_dir, "E1", {"branches": [], "entries": []})
        answer(slice_dir, "E1", answer="Agree", by="pvginkel")
        close_out.fix_now_entry(slice_dir, "E1", "run-slice")
        code, out, _ = run_cli("worklist", slice_dir, "--fixes")
        assert code == 0
        lines = out.splitlines()
        assert lines[0] == "3 entries are ruled fix now"
        assert "B2 · fix now — the ruled change: say 'ready'" in lines
        assert ("B3 · fix now — as the proposal the ruling agreed to says: fix now: "
                "correct 3") in lines
        assert ("E1 · land — the wrap-up's branches, left out of its landing: the "
                "driver lands them, and they are not yours") in lines
        assert "    Ruling: answer: Agree · by pvginkel" in lines
        # the dispatch's view leaves the driver's landing out
        assert "E1 ·" not in close_out.fixes_view(slice_dir, landing=False)
        # carried out, an entry leaves the list
        close_out.fixes_landed(slice_dir, "B3", "fixed in the fixes pass")
        assert [e["id"] for e, _ in close_out.fixes_worklist(slice_dir)] == ["B2", "E1"]
        # the plain worklist names none of them: a ruled entry waits for no
        # wrap-up
        assert [e["id"] for e, _ in close_out.worklist(slice_dir)] == ["B1"]


def test_the_left_out_events_landing_comes_to_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        close_out.append_entry(slice_dir, "event", "The wrap-up was left out", "b",
                               consequence="its fixes stay on branches",
                               proposal="fix now: land the wrap-up's branches")
        # the plain event: the tool's labels, which would send it to a look
        assert close_out.route(entry_of(slice_dir, "E1"))[0] == "wrap-up:look"
        close_out.set_left_out(slice_dir, "E1", {"branches": [{"repo": "/r"}]})
        assert close_out.route(entry_of(slice_dir, "E1")) == close_out.LANDING_ROUTE
        assert not close_out.worklist(slice_dir), "the driver's, not the wrap-up's"
        close_out.render_report(slice_dir)
        doc = report(slice_dir)
        assert "```decision id=E1" in doc
        assert "proposal: \"fix now: land the wrap-up's branches\"" in doc \
            or "proposal: fix now: land the wrap-up's branches" in doc


def test_fixes_card_restates_the_whole_entry_as_its_card():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        run_cli("append", slice_dir, *with_flags(
            EASY, body="\n\n".join(f"Paragraph {i}: " + "the long story " * 25
                                   for i in range(4)),
            proposal="fix now: correct it"))                                  # B1
        answer(slice_dir, "B1", answer="Agree", by="pvginkel")
        close_out.fix_now_entry(slice_dir, "B1", "run-slice")
        # a strike the session wrote in the pass is the driver's to take back
        close_out.strike_entry(slice_dir, "B1", "fixed", by="wrap-up", commit="abc1234")
        close_out.fixes_card(slice_dir, "B1", "the gate went red (output in "
                             "/s/fixes_doc_gate_r2.log)", date="2026-11-15")
        e = entry_of(slice_dir, "B1")
        assert not e["strike"] and not e["ruling"].get("did")
        assert e["notes"][-1]["history"] == "strike" or any(
            "strike taken back" in n["text"][0] for n in e["notes"])
        assert e["restated"]["by"] == close_out.RUN_LOOP
        assert e["restated"]["headline"] == "controller: the status line is wrong"
        assert e["restated"]["body"][0] == (
            "The fix this entry was ruled for did not land in the fixes pass: the gate "
            "went red (output in /s/fixes_doc_gate_r2.log).")
        assert e["restated"]["body"][-1].startswith("Paragraph 3: the long story")
        assert e["proposal"] == close_out.FIXES_CARD_PROPOSAL
        assert e["wrap_up"]["outcome"] == "card" and e["wrap_up"]["by"] == "the run loop"
        assert close_out.route(e)[0] == "card:wrap-up"
        # the operator's ruling stands, and the proposal it ruled on is history
        assert e["ruling"]["answer_lines"] == {"answer": "Agree", "by": "pvginkel"}
        assert any("proposal replaced — was: fix now: correct it" in n["text"][0]
                   for n in e["notes"])
        # filed verbatim at the length it has: well past the 200 words it
        # was once cut to, and every paragraph in it
        card = close_out.card_view(slice_dir, ["B1"])
        assert len(card.split()) > 200
        assert all(f"Paragraph {i}:" in card for i in range(4))


def test_restore_wrap_up_writes_brings_its_work_back_over_no_ruling():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        for _ in range(3):
            run_cli("append", slice_dir, *EASY)                               # B1–B3
        before = store(slice_dir)
        close_out.strike_entry(slice_dir, "B1", "fixed", by=WU, commit="w1" + "0" * 38)
        close_out.strike_entry(slice_dir, "B2", "fixed", by=WU, commit="w2" + "0" * 38)
        restated(slice_dir, "B3", headline="the card", body="its text")
        close_out.propose_entry(slice_dir, "B3", WU, "Card it.", mark="card")
        close_out.append_entry(slice_dir, "event", "the wrap-up's own", "b",
                               consequence="none")                            # E1
        left = store(slice_dir)
        # taken back, the rollback's event in E1's place, B2 and B3 ruled since
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        close_out.append_entry(slice_dir, "event", "left out", "b", consequence="none")
        answer(slice_dir, "B2", answer="card", by="pvginkel")
        answer(slice_dir, "B3", answer="Agree", by="pvginkel")
        restored = close_out.restore_wrap_up_writes(
            slice_dir, before, left, {"w1" + "0" * 38: "p1" + "0" * 38,
                                      "w2" + "0" * 38: "p2" + "0" * 38},
            "the fixes pass landed its branches", date="2026-11-15")
        assert restored == ["B1", "B2", "B3", "E2"]
        b1, b2, b3 = (entry_of(slice_dir, i) for i in ("B1", "B2", "B3"))
        assert b1["strike"]["commit"] == "p1" + "0" * 38
        assert b1["notes"][-1]["history"] == close_out.LANDED
        assert not b2["strike"] and b2["ruling"]["answer_lines"]["answer"] == "card"
        assert "It had struck the entry — fixed (`p2" in " ".join(b2["notes"][-1]["text"])
        assert b3["restated"]["headline"] == "the card" and not b3.get("wrap_up")
        assert b3["proposal"] == entry_of(slice_dir, "B3")["proposal"] != "Card it."
        # the appended entry comes back under a free id
        e2 = entry_of(slice_dir, "E2")
        assert e2["headline"] == "the wrap-up's own"
        assert entry_of(slice_dir, "E1")["headline"] == "left out"



def test_an_entry_is_stamped_when_created_and_keeps_the_time_through_every_update():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        with clock(T1):
            run_cli("append", slice_dir, *DEFECT)                                 # B1
            eid = close_out.append_entry(slice_dir, "event", "an event", "b",
                                         consequence="none")
        assert entry_of(slice_dir, "B1")["created_at"] == T1
        assert entry_of(slice_dir, eid)["created_at"] == T1
        with clock(T2):
            close_out.add_note(slice_dir, "B1", "code-reviewer", "a note")
            close_out.amend_entry(slice_dir, "B1", amended_by="w", note="n",
                                  headline="controller: amended")
            close_out.propose_entry(slice_dir, "B1", WU, "Card it: a design.")
            close_out.render_report(slice_dir)
            close_out.strike_entry(slice_dir, "B1", "fixed", by=WU, commit="a" * 40)
            close_out.strike_entry(slice_dir, eid, "closed")
        b1 = entry_of(slice_dir, "B1")
        assert b1["strike"] and b1["headline"] == "controller: amended"
        assert b1["created_at"] == entry_of(slice_dir, eid)["created_at"] == T1


def test_an_entry_the_wrap_up_appended_comes_back_with_its_own_time():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        before = store(slice_dir)
        with clock(T1):
            close_out.append_entry(slice_dir, "event", "the wrap-up's own", "b",
                                   consequence="none")                        # E1
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        with clock(T2):
            close_out.append_entry(slice_dir, "event", "left out", "b", consequence="none")
            assert close_out.restore_wrap_up_writes(
                slice_dir, before, left, {}, "the fixes pass landed its branches",
                date="2026-11-16") == ["E2"]
        assert entry_of(slice_dir, "E1")["created_at"] == T2
        assert entry_of(slice_dir, "E2")["created_at"] == T1


def test_a_store_from_before_the_creation_time_loads_renders_and_stays_without_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        with clock(T1):
            run_cli("append", slice_dir, *DEFECT)                                 # B1
            run_cli("append", slice_dir, *ACTION)                                 # A1
        close_out.render_report(slice_dir)
        rendered = (report(slice_dir), (slice_dir / close_out.RECORD_NAME).read_text(),
                    close_out.show_view(slice_dir), close_out.list_view(slice_dir))
        assert not any(T1 in text or "created_at" in text for text in rendered)
        old = store(slice_dir)
        for entry in old["entries"]:
            del entry["created_at"]
        (slice_dir / "close-out.json").write_text(json.dumps(old, indent=2) + "\n")
        close_out.render_report(slice_dir)
        assert (report(slice_dir), (slice_dir / close_out.RECORD_NAME).read_text(),
                close_out.show_view(slice_dir), close_out.list_view(slice_dir)) == rendered
        close_out.add_note(slice_dir, "B1", "code-reviewer", "a note")
        close_out.amend_entry(slice_dir, "A1", amended_by="w", note="n",
                              headline="controller: amended")
        assert not any("created_at" in e for e in store(slice_dir)["entries"])


def test_an_entry_the_wrap_up_appended_is_live_where_its_fix_was_taken_out():
    """It had struck its own entry by a commit that did not land with the
    others: back with that strike, the defect counts as fixed."""
    gone = "a" * 40
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out.init_report(slice_dir)
        before = store(slice_dir)
        run_cli("append", slice_dir, *EASY)                       # B1
        close_out.strike_entry(slice_dir, "B1", "fixed", by=WU, commit=gone)
        left = store(slice_dir)
        (slice_dir / "close-out.json").write_text(json.dumps(before))
        assert close_out.restore_wrap_up_writes(
            slice_dir, before, left, {}, "it landed", dropped=[gone]) == ["B1"]
        assert not entry_of(slice_dir, "B1")["strike"]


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
