"""Tests for planning_owed: the actions a plan already owes the operator, seeded into the close-out
report at exit 0, and the criteria that do not word their act.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_owed.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import github_target  # noqa: E402
import planning_owed  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    HOLD_SECTION,
    R_GO,
    R_ISSUES,
    SEED_COMMIT,
    ScriptedLoop,
    commits,
    criterion,
    make_slice,
    plans,
    run_to_exit,
)

# -- the exit-0 seed: Outstanding actions the plan already owes ---------------
#
# AIWF-14: a ruled push hold, and the criteria that wait on it, reached the
# report only when a completion consult happened to notice. The loop enters
# them itself at exit 0 — once, however often it reruns.

def outstanding(slice_dir):
    """The actions part of `close_out.py list`."""
    view = close_out_worklist.list_view(slice_dir)
    return view.split("## decision")[0]


def entries_in_full(slice_dir):
    """Every entry in full, as `close_out.py show` prints it — the rendered
    report carries the ask alone; the body and the Provenance are the
    store's."""
    ids = [eid for eid, _ in close_out_store.live_entries(slice_dir, "action")]
    return close_out_document.show_view(slice_dir, ids)


def test_a_push_hold_is_seeded_once_naming_the_criteria_owed_after_it():
    items = [criterion("V01", "The app serves the new route."),
             criterion("V02", "The dev cluster runs the new chart.",
                       owed_after="../HelmCharts"),
             criterion("V13", "Rolling back the chart restores the old "
                              "route without a manual step.",
                       owed_after="../HelmCharts/")]
    writer = ("plan-writer", {"outcome": "done", "summary": "written"},
              plans(HOLD_SECTION, items))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        report = slice_dir / "close-out.md"
        loop = ScriptedLoop(slice_dir, [writer, R_ISSUES])
        assert run_to_exit(loop) == 4
        assert "Push HelmCharts" not in close_out_worklist.list_view(slice_dir), "exit 0 only"
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]

        fix = ScriptedLoop(slice_dir, [writer])
        assert run_to_exit(fix) == 0
        assert outstanding(slice_dir) == (
            "## action\n"
            "A1 — Push HelmCharts by hand when its hold lifts\n"
            "    Consequence: until you push it, nothing HelmCharts deploys "
            "carries the slice, and V02, V13 stay unproven.\n")
        close_out_document.render_report(slice_dir)   # the run's render, which shows it
        text = report.read_text()
        assert ("**Proposal:** Push it when the hold lifts, then say so: the "
                "session settles V02, V13 after the push.") in " ".join(text.split())
        full = entries_in_full(slice_dir)
        assert ("`plan.md`'s `## Push holds` section holds `../HelmCharts`: "
                "Ruling Q1: the chart bump rides the operator's own "
                "release.") in full
        assert "stay open until the push lands" in full
        assert "- V02 — The dev cluster runs the new chart." in full
        assert "- V13 — Rolling back the chart" in full
        assert "V01" not in full
        assert ("**Provenance:** read — `plan.md`'s `## Push holds` and "
                "`verification.json`'s `owed_after`, seeded by the plan "
                "loop") in full
        assert ("add", str(slice_dir / "close-out.json")) in fix.git_calls
        assert commits(fix) == [SEED_COMMIT]
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out A1: Push HelmCharts by hand when its hold lifts" in log

        # A rerun of the finished loop enters nothing twice, commits nothing.
        again = ScriptedLoop(slice_dir, [])
        assert run_to_exit(again) == 0
        close_out_document.render_report(slice_dir)
        assert report.read_text() == text
        assert not commits(again)


def test_a_github_hold_is_named_as_its_clone_without_cloning_it():
    """The run loop's push check names a `github:` target's repo by its
    scratch clone's directory; the seed names it the same, from the path
    alone — the plan loop never clones."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [])

        def no_clone(*args, **kwargs):
            raise AssertionError("the plan loop cloned")

        saved = github_target.ensure_clone
        github_target.ensure_clone = no_clone
        try:
            assert loop._held_repo_name("github:acme/Widget") == "Widget"
            assert loop._held_repo_name("github:acme/Widget.git") == "Widget"
        finally:
            github_target.ensure_clone = saved


def test_a_criterion_that_words_no_act_is_headed_by_what_it_is_owed_after():
    """As every plan completed before 0.10.178 has it: one action per
    `owed_after`, uncut; a held component names the code repo, as the run
    loop would."""
    long_wait = ("the operator rotates the Vault root token and re-runs the "
                 "cluster bootstrap by hand against the production estate")
    items = [criterion("V05", "Pods resolve the new internal zone.",
                       owed_after="the operator's DNS cutover"),
             criterion("V07", "The bootstrap reads the new token.",
                       owed_after=long_wait)]
    holds = "\n## Push holds\n\n- app — Ruling Q2: ships with the next tag.\n"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(holds, items)), R_GO])
        loop.repo_root = Path(tmp) / "CodeRepo"
        assert run_to_exit(loop) == 0
        view = outstanding(slice_dir)
        assert view.startswith(
            "## action\n"
            "A1 — Push CodeRepo by hand when its hold lifts\n"
            "    Consequence: until you push it, nothing CodeRepo deploys "
            "carries the slice.\n"
            "A2 — Settle V05 after the operator's DNS cutover\n"
            "    Consequence: V05 stays unproven until then; acceptance "
            "does not settle it.\n"
            f"A3 — Settle V07 after {long_wait}\n"), view
        close_out_document.render_report(slice_dir)   # the run's render, which shows it
        text = (slice_dir / "close-out.md").read_text()
        assert "**Proposal:** Push it when the hold lifts.\n" in text
        full = entries_in_full(slice_dir)
        for vid in ("V05", "V07"):
            # the same on every owed-after action: the store's, not the page's
            proposal = (f"**Proposal:** When that has happened, say so: the session "
                        f"settles {vid} in verification.json.")
            assert proposal in full and proposal not in text
        # the page names the criterion by its area, with what it waits on in full
        assert "## Settle V05 (deploy) after the operator's DNS cutover\n" in text
        assert f"## Settle V07 (deploy) after {long_wait}\n" in text
        assert "- V05 — Pods resolve the new internal zone." in full
        assert "marks V05 owed after: the operator's DNS cutover." in full
        assert f"marks V07 owed after: {long_wait}." in full
        assert ("**Provenance:** read — `plan.md`'s `## Push holds`, seeded "
                "by the plan loop") in full
        assert commits(loop)[-1] == SEED_COMMIT
        # The rerun knows each by the criterion it settles.
        again = ScriptedLoop(slice_dir, [])
        again.repo_root = loop.repo_root
        assert run_to_exit(again) == 0
        close_out_document.render_report(slice_dir)
        assert (slice_dir / "close-out.md").read_text() == text


PHONE = "the update's install on the phone"
PHONE_ACT = "Install the app's next update on the phone, from the app itself"
PHONE_HOW = ("1. Rebuild `MyDownloads/Client` with no code change.\n"
             "2. Open the app on the phone and accept the update.\n\n"
             "It worked when the app opens again with the new build number. The app "
             "closing without an 'App installed' screen is no failure.")


def test_criteria_that_share_an_act_get_one_action_in_the_writers_words():
    """AIWF-326: the heading is the writer's `owed_act`, whole, the body its
    `owed_how`, and `settle` finds the action by its field."""
    items = [criterion("V01", "The update installs without a parse error.",
                       owed_after=PHONE, act=PHONE_ACT, how=PHONE_HOW),
             criterion("V02", "The list loads."),
             criterion("V03", "It installs at the first try.", owed_after=PHONE),
             criterion("V04", "No version needs the Jenkins APK.",
                       owed_after=f"`{PHONE}`")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", items)), R_GO])
        assert run_to_exit(loop) == 0
        assert loop.nudges == []
        assert outstanding(slice_dir) == (
            f"## action\nA1 — {PHONE_ACT}\n"
            "    Consequence: V01, V03, V04 stay unproven until then; "
            "acceptance does not settle them.\n")
        (entry,) = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert entry["settles"] == ["V01", "V03", "V04"]
        assert "\n".join(entry["body"]) == (
            f"{PHONE_HOW}\n\nWhat has to hold once it is done:\n\n"
            "- V01 — The update installs without a parse error.\n"
            "- V03 — It installs at the first try.\n"
            "- V04 — No version needs the Jenkins APK.")
        assert entry["proposal"] == (
            "When that has happened, say so: the session settles V01, V03, V04 "
            "in verification.json.")
        close_out_document.render_report(slice_dir)
        text = (slice_dir / "close-out.md").read_text()
        assert f"## {PHONE_ACT}\n" in text and "**Settles:** V01, V03, V04\n" in text
        # what is the same on every such action stays off the page
        assert "say so: the session" not in text and "stay unproven" not in text
        for vid in ("V01", "V03"):
            close_out_rulings.settle_criterion(slice_dir, vid, "pass", ["installed"])
        assert close_out_store.live_ids(slice_dir) == {"A1"}
        close_out_rulings.settle_criterion(slice_dir, "V04", "pass", ["installed"])
        assert close_out_store.live_ids(slice_dir) == set()


def test_work_after_the_act_is_the_actions_proposal():
    """Saying the act has happened settles nothing where a measurement has to
    follow: the proposal names that work, and the rest is the word's."""
    trial = ("card: once production runs the slice, put the trial's five "
             "questions to it in fresh sessions and settle V02 with the counts")
    promote = {"owed_after": "the promotion", "act": "Promote the slice to production",
               "how": "Build `App/Promote-PRD` with the slice's last commit."}
    items = [criterion("V02", "Five answers of five are right.", **promote, work=trial),
             criterion("V03", "Production runs the slice.", owed_after="the promotion"),
             criterion("V05", "The chart rolls out in a minute.",
                       owed_after="../HelmCharts", work="card: time the rollout")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(HOLD_SECTION, items)), R_GO])
        assert run_to_exit(loop) == 0
        assert loop.nudges == []
        hold, act = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert (hold["settles"], act["settles"]) == (["V05"], ["V02", "V03"])
        assert hold["proposal"] == "Push it when the hold lifts. card: time the rollout."
        assert act["proposal"] == (
            f"{trial}. Your word that it has happened settles V03: the session "
            "writes it into verification.json.")
        # it asks for something of its own, so the page carries it
        close_out_document.render_report(slice_dir)
        assert f"**Proposal:** {act['proposal']}\n" in (
            slice_dir / "close-out.md").read_text()


def test_owed_faults_name_what_the_operator_is_not_told():
    ok = {"act": "Promote it", "how": "Run the job."}
    held = {"../HelmCharts"}
    for items, faults in (
            ([criterion("V01", "d")], []),
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion")], []),
            # word for word the same act said twice is one act
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion", **ok)], []),
            ([criterion("V01", "d", "../HelmCharts/", work="card: time it")], []),
            ([criterion("V01", "d", "the promotion"), criterion("V02", "d", "the promotion")],
             ["V01, V02, owed after `the promotion`: no `owed_act`",
              "V01, V02, owed after `the promotion`: no `owed_how`"]),
            ([criterion("V01", "d", "the promotion", **ok),
              criterion("V02", "d", "the promotion", act="Ship it")],
             ["V01, V02, owed after `the promotion`: 2 different `owed_act`s for one act"]),
            ([criterion("V01", "d", "../HelmCharts", act="Push it")],
             ["V01, owed after `../HelmCharts`: a held push, which the loop words, "
              "takes no `owed_act` or `owed_how`"]),
            ([criterion("V01", "d", act="Push it")], ["V01: `owed_act` without `owed_after`"]),
            ([criterion("V01", "d", "the promotion", **ok, work=["a", "b"])],
             ["V01: `owed_work` holds no text"])):
        assert planning_owed.owed_faults(items, held) == faults, items


def test_an_act_nobody_worded_goes_back_to_the_writer_once_and_never_bails():
    bare = [criterion("V05", "Pods resolve the zone.", owed_after="the DNS cutover")]
    worded = [criterion("V05", "Pods resolve the zone.", owed_after="the DNS cutover",
                        act="Switch the zone's DNS over", how="Apply `dns/`.")]
    for fixed, headline in ((worded, "Switch the zone's DNS over"),
                            (bare, "Settle V05 after the DNS cutover")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(
                slice_dir, [("plan-writer", {"outcome": "done"}, plans("", bare)), R_GO],
                nudge_effect=plans("", fixed))
            assert run_to_exit(loop) == 0
            ((role, prompt),) = loop.nudges
            assert role == "plan-writer"
            assert "- V05, owed after `the DNS cutover`: no `owed_act`\n" in prompt
            assert str(planning_owed.PLAN_TEMPLATE_DOC) in prompt
            assert planning_owed.PLAN_TEMPLATE_DOC.is_file()
            assert close_out_store.live_entries(slice_dir, "action") == [("A1", headline)]
            log = (slice_dir / "plan_log.txt").read_text()
            assert ("not worded after a nudge: V05" in log) == (fixed is bare)


def _reseed(slice_dir, items, holds=""):
    """A finished loop run again on a plan that holds `items` now."""
    plans(holds, items)(ScriptedLoop(slice_dir, []))
    again = ScriptedLoop(slice_dir, [])
    assert run_to_exit(again) == 0
    return again, json.loads((slice_dir / "close-out.json").read_text())["entries"]


def test_a_replan_brings_a_seeded_action_to_the_plans_words():
    cutover = {"owed_after": "the DNS cutover", "act": "Switch the zone's DNS over",
               "how": "Apply `dns/`."}
    v05 = criterion("V05", "Pods resolve the zone.", **cutover)
    v06 = criterion("V06", "The old zone is gone.", owed_after="the DNS cutover")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", [v05])), R_GO])
        assert run_to_exit(loop) == 0
        # a criterion more on the act: the same action settles it too
        again, (a1,) = _reseed(slice_dir, [v05, v06])
        assert commits(again) == [SEED_COMMIT]
        assert a1["settles"] == ["V05", "V06"] and "- V06 — The old zone" in a1["body"][-1]
        assert a1["notes"][-1]["by"] == "the plan loop"
        assert "settles — was: V05" in a1["notes"][-1]["text"]
        # the act reworded, with nobody's words on the entry: reworded there
        reworded = dict(v05, owed_act="Move the zone to the new DNS server")
        _, (a1,) = _reseed(slice_dir, [reworded, v06])
        assert a1["headline"] == "Move the zone to the new DNS server"
        # once somebody corrected it, their words stay while the criteria do
        close_out_edits.amend_entry(slice_dir, "A1", amended_by="operator", note="clearer",
                                    headline="Move the zone")
        again, (a1,) = _reseed(slice_dir, [v05, v06])
        assert a1["headline"] == "Move the zone" and not commits(again)
        # struck, it is not brought back; a criterion it does not settle is asked
        close_out_edits.strike_entry(slice_dir, "A1", "moved", by="operator")
        again, entries = _reseed(slice_dir, [v05, v06])
        assert len(entries) == 1 and not commits(again)
        v07 = criterion("V07", "The TTL is an hour.", owed_after="the DNS cutover")
        _, (a1, a2) = _reseed(slice_dir, [v05, v06, v07])
        assert a1["strike"]["reason"] == "moved" and a2["settles"] == ["V07"]


def test_actions_seeded_before_the_field_are_joined_not_doubled():
    """A store of a plugin before 0.10.178, planned again: its one action per
    criterion becomes the one per act, and one somebody wrote on stays."""
    words = {"act": "Switch the zone's DNS over", "how": "Apply `dns/`."}
    items = [criterion("V05", "a", "the DNS cutover", **words),
             criterion("V06", "b", "the DNS cutover"),
             criterion("V07", "c", "the DNS cutover")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans("", [])), R_GO])
        assert run_to_exit(loop) == 0
        for vid in ("V05", "V06", "V07"):
            close_out_store.append_entry(
                slice_dir, "action", f"Settle {vid} after the DNS cutover", f"{vid} — d",
                consequence=f"{vid} stays unproven until then; acceptance does not "
                            "settle it.",
                provenance="read — `verification.json`'s `owed_after`, seeded by the "
                           "plan loop",
                proposal=f"When that has happened, say so: the session settles {vid} in "
                         "verification.json.")
        close_out_edits.add_note(slice_dir, "A3", "plan-writer", "the TTL is what takes long")
        _, (a1, a2, a3) = _reseed(slice_dir, items)
        assert a1["headline"] == words["act"] and a1["settles"] == ["V05", "V06", "V07"]
        assert a2["strike"]["reason"] == "the same act as A1, which settles its criteria"
        assert a3["strike"] is None
        again, entries = _reseed(slice_dir, items)
        assert entries == [a1, a2, a3] and not commits(again)


def test_two_holds_of_one_repo_are_one_push():
    holds = ("\n## Push holds\n\n- app — Ruling Q2: ships with the next tag.\n"
             "- web — Ruling Q3: after the app.\n")
    items = [criterion("V01", "The app runs.", owed_after="app"),
             criterion("V02", "The site runs.", owed_after="web")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         plans(holds, items)), R_GO])
        loop.repo_root = Path(tmp) / "CodeRepo"
        assert run_to_exit(loop) == 0
        (entry,) = json.loads((slice_dir / "close-out.json").read_text())["entries"]
        assert entry["headline"] == "Push CodeRepo by hand when its hold lifts"
        assert entry["settles"] == ["V01", "V02"]
        body = "\n".join(entry["body"])
        assert "holds `app`: Ruling Q2" in body and "holds `web`: Ruling Q3" in body


def test_no_hold_and_nothing_owed_leaves_the_report_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []

        def writer_effect(loop):
            seen.append((slice_dir / "close-out.json").read_text())
            plans("", [criterion("V01", "The app serves the new route.")])(loop)

        loop = ScriptedLoop(slice_dir, [("plan-writer", {"outcome": "done"},
                                         writer_effect), R_GO])
        assert run_to_exit(loop) == 0
        assert (slice_dir / "close-out.json").read_text() == seen[0]
        assert not (slice_dir / "close-out.md").exists()
        assert commits(loop) == [("commit", "-m", "slice 099: close-out report")]


def test_a_struck_entry_with_the_seeded_headline_is_not_entered_again():
    """Striking is how the operator or the wrap-up settled it —
    a replan must not bring it back."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        close_out_store.append_entry(
            slice_dir, "Outstanding actions",
            "Push HelmCharts by hand when its hold lifts", "pushed",
            consequence="none", provenance="read")
        close_out_edits.strike_entry(slice_dir, "A1", "pushed 2026-09-20",
                                     by="operator")
        before = (slice_dir / "close-out.json").read_text()
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"},
             plans(HOLD_SECTION, [criterion("V02", "Runs the new chart.",
                                            owed_after="../HelmCharts")])),
            R_GO])
        assert run_to_exit(loop) == 0
        assert (slice_dir / "close-out.json").read_text() == before
        assert not commits(loop)
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out A1 already holds: Push HelmCharts" in log


def test_a_report_that_refuses_the_seed_is_logged_not_a_failed_plan():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "close-out.json").write_text("{ not json\n")
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"}, plans(HOLD_SECTION, [])),
            R_GO])
        assert run_to_exit(loop) == 0
        assert not commits(loop)
        log = (slice_dir / "plan_log.txt").read_text()
        assert "close-out entry not written (" in log
        assert "is not valid JSON" in log


def test_the_seed_commits_on_the_base_branch_only():
    """The seed writes into the shared tree like every other commit of the
    loop's: a tree moved off the base bails before anything is appended."""
    def moves_the_tree(loop):
        loop.branch = "phase/191-P3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done"}, plans(HOLD_SECTION, [])),
            R_GO + (moves_the_tree,)])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/191-P3, not main" in bail["details"]
        assert "Push HelmCharts" not in close_out_worklist.list_view(slice_dir)
        # Back on base, the rerun (phase done) seeds it.
        rerun = ScriptedLoop(slice_dir, [])
        assert run_to_exit(rerun) == 0
        assert "A1 — Push HelmCharts by hand" in close_out_worklist.list_view(slice_dir)
        assert commits(rerun) == [SEED_COMMIT]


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
