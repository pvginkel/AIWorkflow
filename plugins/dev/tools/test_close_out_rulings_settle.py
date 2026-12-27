"""Tests for close_out_rulings's `settle` — a criterion owed after an operator's action, its
verdict written into verification.json and the action that waited on it struck.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_rulings_settle.py` or via pytest.
"""

import difflib
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
from testkit_close_out import _files, entry_of, make_slice, run_cli, store  # noqa: E402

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
        close_out_store.init_report(slice_dir)
    return slice_dir


def _verification(slice_dir):
    return {i["id"]: i for i in
            json.loads((slice_dir / "verification.json").read_text())["items"]}


def _seed_owed(slice_dir, vid, after):
    """The action plan_loop.py seeded before 0.10.178 for a criterion owed
    after anything but a push hold: no `settles`, known by its headline."""
    return close_out_store.append_entry(
        slice_dir, "Outstanding actions", f"Settle {vid} after {after}",
        f"{vid} — d\n\n`verification.json` marks {vid} owed after: {after}. The run "
        "cannot take that action; settle the criterion once it has happened.",
        consequence=f"{vid} stays unproven until then; the test phase does not settle it.",
        provenance="read — `verification.json`'s `owed_after`, seeded by the plan loop",
        proposal=f"When that has happened, say so: the session settles {vid} in "
                 "verification.json.")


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
        today = close_out_store._today()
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
        close_out_document.render_report(slice_dir)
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
                  "provenance": f"read — verification.json, {close_out_edits.SEEDED}",
                  "proposal": "When that has happened, say so: the session settles V01, "
                              "V06b in verification.json."}
        assert close_out_edits.seed_action(slice_dir, act, "1. Open it.", **seeded,
                                           settles=["V01", "V06b"]) == ("A1", "entered")
        assert close_out_edits.seed_action(slice_dir, "Settle V01 after the deploy", "b", **seeded,
                                           settles=["V09"]) == ("A2", "entered")
        assert "**Settles:** V01, V06b" in close_out_document.show_view(slice_dir, ["A1"])
        close_out_wrap_up.restate_entry(slice_dir, "A1", "wrap-up", "Try the link", "Try it.")
        close_out_document.render_report(slice_dir)
        text = (slice_dir / "close-out.md").read_text()
        assert "## Try the link\n\nTry it.\n\n**Settles:** V01, V06b\n" in text
        close_out_rulings.settle_criterion(slice_dir, "V01", "pass", ["opened"])
        a1, a2 = store(slice_dir)["entries"]
        assert a1["strike"] is None and a2["strike"] is None
        assert a1["notes"][-1]["text"] == [
            "V01 settled pass in verification.json; V06b still owed."]
        close_out_rulings.settle_criterion(slice_dir, "V06b", "fail", ["a 404"])
        a1, a2 = store(slice_dir)["entries"]
        assert a1["strike"]["reason"] == \
            "settled V01 pass, V06b fail in verification.json"
        assert a2["strike"] is None
        close_out_rulings.settle_criterion(slice_dir, "V09", "pass", ["seen"])
        assert close_out_store.live_ids(slice_dir) == set()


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
    today = close_out_store._today()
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
    today = close_out_store._today()
    settled = f"Settled pass after {DEPLOY}, {today}."
    with tempfile.TemporaryDirectory() as tmp:
        assert _settle_held(tmp, "needs", "Needs the display.") == settled
        assert _settle_held(tmp, "other", "Only a display shows it.") == \
            f"Only a display shows it. {settled}"
    # the rule, case by case: replaced where the held one is nothing or the
    # one-sentence placeholder, followed by the sentence everywhere else
    for held in (None, "", "  ", 7, "Needs the display.", "Needs the garage display",
                 "Needs a memory line from the display.", "  Needs the display?  "):
        assert close_out_rulings._settled_rationale(held, "pass", DEPLOY, today) == settled, held
    for held in ("Only a display shows it.",
                 "Earned what the run can prove; remaining needs the display.",
                 "Needs the display; the offline half is proven.",
                 "Needs the display. Offline: proven.",
                 "Needs: the display.", "Needsless to say, proven.", OFFLINE_HALF):
        assert close_out_rulings._settled_rationale(held, "pass", DEPLOY, today) == \
            f"{held} {settled}", held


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


def test_settling_again_replaces_the_sentence_an_earlier_settle_wrote():
    today = close_out_store._today()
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
        assert close_out_rulings._settled_rationale(held, "fail", DEPLOY, today,
                                                    again=again) == expected, held


def _seed_hold(slice_dir, rows):
    """The action plan_loop.py seeded before 0.10.178 for a `## Push holds`
    repo with criteria owed after the push: no `settles`, known by its rows."""
    return close_out_store.append_entry(
        slice_dir, "Outstanding actions", "Push HelmCharts by hand when its hold lifts",
        "`plan.md`'s `## Push holds` section holds `../HelmCharts`: review first\n\n"
        "Criteria owed after that push — the run cannot prove them, so they stay open "
        "until the push lands and are settled after it:\n\n" + "\n".join(rows),
        consequence="until you push it, nothing HelmCharts deploys carries the slice.",
        provenance="read — `plan.md`'s `## Push holds`, seeded by the plan loop",
        proposal="Push it when the hold lifts, then say so.")


def test_settling_a_push_holds_criteria_notes_its_action_until_the_last_is_settled():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = _owed_slice(tmp, [
            _criterion("V01", "../HelmCharts", "owed"),
            _criterion("V02", "../HelmCharts", "owed"),
            _criterion("V03", "../HelmCharts", "owed")])
        _seed_hold(slice_dir, ["- V01 — the chart deploys", "- V02"])           # A1
        _seed_hold(slice_dir, ["- V03 — the other chart"])                       # A2
        _seed_hold(slice_dir, ["- V01 — the chart deploys"])                     # A3
        close_out_edits.strike_entry(slice_dir, "A3", "superseded by A1")
        today = close_out_store._today()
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
        close_out_rulings.settle_criterion(slice_dir, "V01", "pass", ["the chart is live"])
        assert close_out_rulings.close_report(slice_dir, by="run-slice",
                                              date="2026-11-01") == (1, [])
        closed = store(slice_dir)["closed"]
        assert closed == {"date": "2026-11-01", "by": "run-slice"}
        a3_strike = entry_of(slice_dir, "A3")["strike"]
        assert a3_strike["reason"].startswith("closed with the report, 2026-11-01")
        first = _verification(slice_dir)["V02"]
        today = close_out_store._today()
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
            close_out_document.show_view(slice_dir, ["A1"])
        # the same settle again changes nothing, and writes nothing
        verification = (slice_dir / "verification.json").read_bytes()
        files = _files(slice_dir)
        code, out, err = run_cli("settle", slice_dir, "V02", "--verdict", "pass",
                                 "--evidence", "the operator: redeployed, green")
        assert code == 2 and not out and "settle changes nothing on V02" in err, err
        assert (slice_dir / "verification.json").read_bytes() == verification
        assert _files(slice_dir) == files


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
