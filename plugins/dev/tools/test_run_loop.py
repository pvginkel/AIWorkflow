"""Tests for run_loop.RunLoop — the phased-plan loop as a state machine.

Sessions, git, kc's project list, and the deterministic test gate are faked:
each test scripts the sequence of (role, outcome) verdicts it expects the
driver to request — plus the gate's green/red sequence — and asserts on
transitions, caps, plan stamps, state.json, and bail-outs. No kc session is
created, no claude process is spawned, and no real suite runs.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_loop.py` or via pytest.
"""

import contextlib
import copy
import fcntl
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import types
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import asks_checks  # noqa: E402
import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_fixes  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import close_out_wrap_up  # noqa: E402
import detached_run  # noqa: E402
import driver_config  # noqa: E402
import failed_tests  # noqa: E402
import gate_commands  # noqa: E402
import gate_output  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import labeller_tools  # noqa: E402
import loop_basics  # noqa: E402
import loop_errors  # noqa: E402
import loop_git  # noqa: E402
import loop_halts  # noqa: E402
import loop_locks  # noqa: E402
import plan_phases  # noqa: E402
import plan_rulings  # noqa: E402
import plugin_install  # noqa: E402
import red_measurement  # noqa: E402
import refactor_split  # noqa: E402
import review_funding  # noqa: E402
import role_verdicts  # noqa: E402
import run_questions  # noqa: E402
import spec_repo_push  # noqa: E402
import step_lists  # noqa: E402
import sweep_prompts  # noqa: E402
import testkit_fixes  # noqa: E402
from plan_phases import parse_plan, stamp_phase  # noqa: E402
from plan_rulings import parse_rulings  # noqa: E402
from testkit_detached_run import exit_record, run_record  # noqa: E402
from testkit_driver import (  # noqa: E402
    PROJECT,
    Bailout,
    RunLoop,
    environment_id,  # noqa: E402
    patched,
    run_loop,
)
from testkit_environment import (  # noqa: E402
    KC_DOWN,
    LOST_LINE,
    describing,
    kc_time,
    oom_entry,
)
from testkit_fixes import (  # noqa: E402
    FIX_LABELS,
    FIXES,
    FIXES_DONE,
    FixesLoop,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    left_out_world,
    reports,
    ruled_fix,
    takes_back,
)
from testkit_gate import (  # noqa: E402  # noqa: E402
    APP_TEST,
    CEXEC_MISSING,
    COVERAGE_BAR,
    GOLDEN_EXIT,
    LONG_AGO,
    TREE,
    KcExitLoop,
    MissingToolLoop,
    base_tree,
    fixer_prompt,
    gate_diffs,
    gate_fix_prompts,
    gate_rows,
    outputs_of,
    root_components,
    spec_gate_run,
    split_components,
    suite_writes,
    touched_gate_run,
    tree_is,
)
from testkit_git import (  # noqa: E402
    commit_file,
    edit,
    local_commit,
    plain_git,
    pushed,
    real_log,
    sh,
    with_origin,
)
from testkit_locks import ago, driver_record, live_process  # noqa: E402
from testkit_loop import (  # noqa: E402  # noqa: E402
    TAIL,
    TIMED_OUT,
    WEEKLY_LIMIT_TEXT,
    FetchingLoop,
    RealGitLoop,
    ScriptedLoop,
    SpawningLoop,
    V,
    call,
    dry_run_from,
    dry_run_repo,
    fixer_in,
    halt_file,
    raises_the_halt,
    run_to_exit,
    same_repos,
    wait,
)
from testkit_measured import (  # noqa: E402
    FIXED,
    SELECTING_RC,
    ListingLoop,
    SelectingLoop,
    listing_run,
    measurement,
    names_tests,
    one_suite,
    selecting_run,
)
from testkit_phase import (  # noqa: E402
    DEAD_ROUND_DIFF,
    commits_round,
    cuts_and_commits,
    dead_round_in,
    edit_line,
    gated_specs,
    moved_base,
    real_code_slice,
    real_shared_slice,
    set_aside_dir,
    shared_run,
    spec_check_cmd,
    spec_check_hint,
    specs_as_target,
    specs_phase,
    specs_worktree,
)
from testkit_plugin_install import skill_md, skills_installed  # noqa: E402
from testkit_script import (  # noqa: E402
    DONE,
    FIXER_FIXES,
    FIXER_IN_SLICE,
    FIXER_ISSUES,
    FIXER_UNPLACED,
    RED_TAIL,
    VERDICT_TAIL,
    fixer_commits,
    fixes_the_suite,
    mends,
    records_verdicts,
    sweep_fix,  # noqa: E402
    write_review_file,
)
from testkit_slice import (  # noqa: E402
    DEBRIEF_ASK,
    DOC_SELECTING_RC,
    DOCS,
    GITHUB,
    MIGRATIONS_RC,
    NO_WRAP_UP,
    PASSED,
    SETUP_ARGV,
    T_OLD,
    T_RACE,
    T_SORT,
    append_phase,
    component_argv,
    creating_plan,
    debrief_rows,
    doc_run,
    entries_in_full,
    entry_of_store,
    flat,
    green_sweep,
    held_sibling_slice,
    kc_lists,
    kc_said,
    lint_argv,
    load_report,
    load_state,
    make_sibling,
    make_slice,
    merged_state,
    phase_section,
    plant_waiting,
    pushes,
    put_asides,
    pytest_red,
    rc,
    records_in,
    reported,
    resume_state,
    reviewed,
    reviews_of,
    rows_of,
    ruled_plan,
    sibling_phase_slice,
    tail_world,
    the_one_entry,
    write_criteria,
)
from testkit_spec_push import (  # noqa: E402
    SPEC_KEYS,
    diverge,
    in_origin,
    on_a_hand_branch,
    origin_main,
    spec_note,
    spec_with_origin,
)
from testkit_step_lists import (  # noqa: E402
    advancing,
    close_out_step,
    fake_clock,
    pilot,
    progress_of,
    sent_step,
    still_clock,  # noqa: E402
    whys,
)
from testkit_sweep import (  # noqa: E402
    API,
    EVERY,
    KcCountsLoop,
    SweepRunLoop,
    counted,
    kc_pytest_out,
    run_sweep,
    sweep_block_of,
    sweep_row,
    tail_repo,
    verbs,
)
from testkit_verdicts import (  # noqa: E402
    ADVISORY,
    BLOCKER,
    FAILED,
    HANDOVER,
    MAJOR,
    MINOR,
    RAISED,
    RAISED_SAID,
    REVIEW_FINDINGS,
    SHA_A,
    SHA_B,
    SHA_B2,
    SHA_C,
    bump_row,
    ledger,
)
from testkit_wrap_up import SW1, W1, WRAP, WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- the phase loop -----------------------------------------------------------

def test_happy_path_two_phases():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script, "not every scripted verdict was consumed"
        state = load_state(slice_dir)
        assert state["run_phase"] == "done"
        assert state["phases"]["1"]["status"] == "merged"
        assert state["phases"]["2"]["status"] == "merged"
        # one gate run per phase, green, ff-merges, driver stamps
        assert r.gate_calls == [("1", True), ("2", True)]
        merges = r.fake_git.mutations("merge")
        phase_merges = [c for _, c in merges if any(
            f"phase/074-P{p}" in a for p in ("1", "2") for a in c)]
        assert len(phase_merges) == 2
        assert all("--ff-only" in c for _, c in merges)
        plan = (slice_dir / "plan.md").read_text()
        assert plan.count("✅ DONE") == 2
        # the stamp is committed in the specs repo, plan.md staged by name;
        # the only other driver commit there is the close-out report's
        # creation, its store staged by name too
        specs = r.fake_git.specs_ops()
        adds = [c for c in specs if c[2] == "add"]
        commits = [c for c in specs if c[2] == "commit"]
        assert [[Path(a).name for a in c[3:]] for c in adds] == \
            [["close-out.json"], ["plan.md"], ["plan.md"]]
        assert any("stamp P1 done" in " ".join(c) for c in commits)
        assert any("close-out report" in " ".join(c) for c in commits)
        assert not (slice_dir / "bailout.json").exists()


def test_executor_prompt_carries_phase_and_plan():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "Execute phase P1 of" in prompt
        assert "plan.md" in prompt
        assert "phase/074-P1" in prompt
        assert "done-record" in prompt
        assert "**Done (P1).**" in prompt
        assert f"kc project test --project {PROJECT}" in prompt
        # the digest rides the dispatch: the phase's own section, whole
        assert "# Orientation digest — phase P1" in prompt
        assert "### P1 — First phase" in prompt
        assert "Read the whole plan" not in prompt


def test_executor_digest_carries_the_slice_and_every_round_gets_it():
    """The digest is built per round from the files as they stand: the
    slice's intent paragraph, the plan's rulings, verification.json's items,
    earlier phases' done-records (not their text), later phases' headings,
    and what earlier phases changed — one `--stat` per merged phase, over
    that phase's own landed range in the repo it landed in."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "Groundwork", done=True,
                          body="Lay the groundwork carefully.\n\n"
                               "**Done (P1).** Laid; the seam is `x.py`.\n"),
            ("2", "The feature"),
            ("3", "The cleanup"),
        ])
        plan = slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n",
            "## Requirements / rulings\n\n- R1. Ship it.\n"
            "- Ruling (2026-08-23): narrow.\n\n## Phases\n")
            + "\n## Not in scope\n\n- The moon.\n")
        (slice_dir / "slice.md").write_text(
            "# Slice 074 — Test\n\n**Feature.** The slice's intent,\n"
            "two lines of it.\n\nFiled by triage.\n")
        (slice_dir / "verification.json").write_text(json.dumps({"items": [
            {"id": "V01", "area": "core", "description": "It ships."}]}))
        script = [V["exec_done"], FIXER_ISSUES,   # P2: initial, fixer,
                  V["exec_done"],                        # gate fix
                  V["exec_done"], V["review_signoff"],   # P3, the review
                  *VERDICT_TAIL]
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        r.fake_git.stat = " x.py | 2 +-\n 1 file changed, 1 insertion(+)"
        # an earlier phase landed in a sibling repo too — P1 is stamped done
        # in the plan, so the loop never creates its record and the merged
        # record is seeded at the first digest instead
        orig = r._phase_digest

        def seeded(phase_id):
            if "1" not in r.state["phases"]:
                r._phase_state("1").update(
                    status="merged",
                    landed={"root": "/elsewhere/Sibling", "base": "s1b",
                            "head": "s1h"})
            return orig(phase_id)
        r._phase_digest = seeded
        assert run_to_exit(r) == 0
        writers = [p for role, p in r.prompts if role == "code-writer"]
        first, fix, third = writers[0], writers[1], writers[2]
        for prompt in (first, fix):
            assert "# Orientation digest — phase P2" in prompt
            assert "**Feature.** The slice's intent,\ntwo lines of it." in prompt
            assert "Filed by triage" not in prompt
            assert "- Ruling (2026-08-23): narrow." in prompt
            assert "- The moon." in prompt
            assert "### P2 — The feature" in prompt
            # P1 contributes its done-record, not its text
            assert "**Done (P1).** Laid; the seam is `x.py`." in prompt
            assert "Lay the groundwork carefully" not in prompt
            assert f"- P3 — The cleanup (Target: {PROJECT})" in prompt
            assert "- V01 (core) — It ships." in prompt
            assert " x.py | 2 +-" in prompt
            assert "P1 in /elsewhere/Sibling:" in prompt
        assert "digested below" in fix
        # P3's writer sees P2's landed range, in the repo P2 landed in
        assert f"P2 in {repo}:" in third
        stats = [(root, c) for root, c in r.fake_git.calls
                 if c[0] == "diff" and c[1].startswith("--stat")]
        assert (Path("/elsewhere/Sibling"),
                ("diff", "--stat=100", "s1b..s1h")) in stats
        assert (repo, ("diff", "--stat=100", "base123..abc123")) in stats
        # never the base branch since the slice began
        assert not [c for _, c in stats
                    if c[2].endswith(("..main", "..base123"))]


def test_phase_digest_logs_a_record_it_could_not_summarise():
    """The driver says in log.txt which earlier record rode the digest whole
    — a run whose writers wrote records off-shape leaves a trail."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "Groundwork", done=True,
                          body="**Done (P1).** Laid; no block behind it.\n"),
            ("2", "The feature"),
        ])
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert ("[P2] digest: P1's done-record has no 'Later phases:' block "
                "— carried whole") in (slice_dir / "log.txt").read_text()
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "**Done (P1).** Laid; no block behind it." in prompt


def test_the_slice_review_reads_the_sweep_as_fact():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "code-reviewer")
        flat = prompt.replace("\n", " ")
        # the sweep's report is the gate paragraph, stated as fact
        assert "Deterministic fact from the driver" in prompt
        assert "GREEN" in prompt
        assert "an established input, so do not re-run them" in flat
        assert "Targeted runs remain yours" in flat
        # the slice model is explicit: testing and docs run after it
        assert "The test phase verifies the slice end to end" in flat
        assert "their absence is not a finding" in flat


# -- the review set: a phase's work outside its Target (AIWF-37) ---------------
#
# Ansible slice 036 (Target: root) committed its work into thirteen
# /work/scratch clones, listed in a ledger beside the plan; its reviewer was
# handed root's empty range and a GREEN about a suite the phase never touched.

def review_set_slice(tmp, review="Review: ledger.md\n"):
    return make_slice(tmp, phases=[("1", "Migrate", PROJECT, False, review)])


def writes(path, text):
    """A script step's effect: the session wrote `text` to `path`."""
    def effect(loop):
        Path(path).write_text(text)
    return effect


def test_the_slice_review_reads_a_phases_ledger_commits_beside_its_range():
    """AIWF-37 and AIWF-290: the commits a phase's `Review:` file gained
    since the phase began are sections of the slice review's diff, each in
    its clone's file; a pair the file held before the phase is not the
    phase's. The sweep ran in no ledger clone, and the review is told so."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = review_set_slice(tmp)
        path = slice_dir / "ledger.md"
        a, b = Path(tmp) / "scratch" / "A", Path(tmp) / "scratch" / "B"
        a.mkdir(parents=True)
        b.mkdir(parents=True)
        path.write_text(ledger(("A", str(a), SHA_A)))
        mine = ledger(("A", str(a), SHA_A), ("B", str(b), SHA_B))
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(path, mine)), V["review_signoff"],
            *TAIL], repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(a): str(a), str(b): str(b)}
        g.parents = {SHA_A: "a1" * 20, SHA_B: "b1" * 20}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["phases"]["1"]["review_set_start"] == [
            [str(a), SHA_A]]
        out = slice_dir / "review" / "diff_r1"
        assert sorted(f.name for f in out.glob("*.diff")) == [
            "B.diff", "repo.diff"]
        assert (out / "B.diff").read_text().startswith(
            f"{b} — P1, ledger ledger.md: git diff b1b1b1b1b1b1.."
            f"{SHA_B[:12]}\n\n{g.stat}\n\n")
        assert (out / "repo.diff").read_text().startswith(
            f"{repo} — P1: git diff base123..abc123\n")
        prompt = reviews_of(r)[0]
        flat = " ".join(prompt.split())
        assert (f"- {b}: {out / 'B.diff'} (P1, ledger ledger.md: "
                f"{LEDGER_SUMMARY})") in prompt
        assert SHA_A[:12] not in prompt
        assert f"the driver ran no suite in {b}, so their test state" in flat
        assert "\n\n\n" not in prompt


def test_a_phase_that_changed_nothing_the_driver_can_diff_is_named():
    """An Ansible phase's work once sat in thirteen scratch clones while its
    Target's range was empty: a phase with no diff and no ledger commit is a
    row the review is asked to settle."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = reviews_of(r)[0]
        assert run_loop.REVIEW_EMPTY_ROW.format(
            phase_id="1", target=PROJECT) in prompt
        assert not list((slice_dir / "review" / "diff_r1").glob("*.diff"))
        assert "ran no suite in" not in prompt


def test_a_ledger_line_the_slice_review_cannot_diff_is_a_row_and_in_no_file():
    """Slice 055's shape (AIWF-62): a bump row naming its parent after the
    phase's commit is no pair, and a clone that is no checkout cannot be
    diffed; each is a row for the reviewer to settle."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = review_set_slice(tmp)
        path = slice_dir / "ledger.md"
        mine = (ledger(("A", "/work/scratch/A", SHA_A))
                + bump_row("/work/scratch/B", SHA_B, SHA_B2))
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(path, mine)), V["review_signoff"],
            *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = " ".join(reviews_of(r)[0].split())
        assert (f"- P1: /work/scratch/A {SHA_A} in ledger.md — not a git "
                "checkout, so its changes are not in the files above") in prompt
        assert (f"- P1: ledger.md names more than one commit for "
                f"/work/scratch/B on one line ({SHA_B}, {SHA_B2}) — the "
                "driver cannot tell which is the phase's") in prompt
        assert "A row naming a commit of a phase's, or a `Review:` line, the " \
            "driver could not diff is yours to settle" in prompt
        log = (slice_dir / "log.txt").read_text()
        assert ("slice review: P1 ledger ledger.md names more than one commit "
                "for /work/scratch/B on one line") in log


# -- a phase's commits outside its Target, by its writer's word (AIWF-342) -----

def commits_there(repo, *files, on=None):
    """A commit in `repo` that changes `files`, each to a line of its own, on
    the branch `on` or the one checked out; its sha."""
    if on:
        sh(repo, "checkout", "-q", "-B", on)
    for name in files:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name} now\n")
        sh(repo, "add", name)
    sh(repo, "commit", "-qm", f"changes {', '.join(files)}")
    return sh(repo, "rev-parse", "HEAD")


def outside_run(tmp, made, body="", tail=TAIL, outcome="done"):
    """A phase on the code repo whose writer commits there and, by `made`, given
    the specs repo and the code repo, elsewhere: what `made` answers is its
    verdict's `commits`. The review and the docs run after it, over real git."""
    slice_dir, repo = make_slice(
        tmp, phases=[("1", "Backend", PROJECT, False, body)],
        config=rc(push=False))
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    (specs / "golden").mkdir()
    for name in ("card.md", "private.md"):
        (specs / "golden" / name).write_text(f"{name} before\n")
    for where in (specs, repo):
        sh(where, "init", "-q", "-b", "main")
        sh(where, "add", "-A")
        sh(where, "commit", "-qm", "init")
    verdict = {"outcome": outcome, "summary": "built"}

    def works(loop):
        commits_there(repo, "src/work.py")
        verdict["commits"] = made(specs, repo)
    r = RealGitLoop(slice_dir, [
        ("code-writer", verdict, works),
        *([V["review_signoff"], *tail] if outcome == "done" else [])],
        repo_root=repo)
    return slice_dir, specs, r, run_to_exit(r)


def named(repo, sha):
    return {"repo": str(repo), "sha": sha}


def test_a_phases_commit_outside_its_target_is_in_the_reviews_and_the_docs_files():
    """RecipeImportServer slice 004's P3 targeted the backend and moved a golden
    card in the spec repo, which can turn the suite green by itself: no file
    held it and no row said so. A commit on the phase's own branch is in its
    range, and one of the slice's folder alone in no file, as before."""
    seen = {}

    def made(specs, repo):
        seen["card"] = commits_there(specs, "golden/card.md")
        note = commits_there(specs, "slices/074_test_slice/notes.md")
        return [named(specs, seen["card"][:12]), named(specs, note),
                named(repo, sh(repo, "rev-parse", "HEAD"))]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(tmp, made)
        assert code == 0 and not r.script
        kept = load_state(slice_dir)["phases"]["1"]["outside_commits"]
        assert kept[0] == named(specs, seen["card"]) and len(kept) == 2
        for role, folder in (("code-reviewer", "review/diff_r1"),
                             ("doc-writer", "doc_phase")):
            files = sorted(f.name for f in (slice_dir / folder).glob("*.diff"))
            assert files == ["repo.diff", "specs.diff"], role
            text = (slice_dir / folder / "specs.diff").read_text()
            assert text.startswith(
                f"{specs} — P1, a commit outside its Target: git diff "), role
            assert f"..{seen['card'][:12]}\n" in text
            assert "+golden/card.md now" in text and "notes.md" not in text
            assert text.count("git diff ") == 1
            [prompt] = [p for who, p in r.prompts if who == role]
            assert f"- {specs}: {slice_dir / folder / 'specs.diff'} (P1" \
                in prompt
            assert "changes nothing but paths" not in prompt
        [review] = reviews_of(r)
        assert f"the driver ran no suite in {specs}" in flat(review)


def test_a_phases_commit_the_driver_cannot_diff_has_a_row_that_says_so():
    def made(specs, _):
        commits_there(specs, "golden/card.md", on="side")
        sh(specs, "checkout", "-q", "main")
        commits_there(specs, "api.md")
        sh(specs, "merge", "-q", "--no-edit", "side")
        return [named(specs, "f" * 40),
                named(specs, sh(specs, "rev-list", "--max-parents=0", "HEAD")),
                named(specs, sh(specs, "rev-parse", "HEAD")),
                named(specs.parent / "gone", "a" * 40), "the golden card"]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(tmp, made)
        assert code == 0 and not r.script
        for role in ("code-reviewer", "doc-writer"):
            [prompt] = [flat(p) for who, p in r.prompts if who == role]
            for what in (f"{specs} {'f' * 40} — no such commit there",
                         "— a root commit, with no parent",
                         "— a merge commit, whose diff",
                         f"{'a' * 40} — not a git checkout",
                         '"the golden card" — unreadable'):
                assert what in prompt, (role, what)
            assert prompt.count(
                "- P1, a commit its writer reported outside its Target: ") == 5
            assert "changed nothing in" not in prompt
        assert not (slice_dir / "review" / "diff_r1" / "specs.diff").exists()
    # and a report that is no list at all
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        _, _, r, code = outside_run(tmp, lambda *_: "one in the specs")
        assert code == 0
        assert '"one in the specs" — unreadable' in flat(reviews_of(r)[0])


def test_a_commit_outside_a_target_holds_back_what_is_never_to_be_printed():
    """By a `Review:` line or the writer's word, in the review as in the docs;
    where nothing else is in it, a row says so."""
    for ledgered in (False, True):
        def made(specs, _, ledgered=ledgered):
            both = [commits_there(specs, "golden/card.md", "golden/private.md"),
                    ""]
            (specs / "golden" / "private.md").write_text("once more\n")
            sh(specs, "commit", "-qam", "private")
            both[1] = sh(specs, "rev-parse", "HEAD")
            if not ledgered:
                return [named(specs, sha) for sha in both]
            path = specs / "slices" / "074_test_slice" / "ledger.md"
            path.write_text(ledger(*(("it", str(specs), sha)
                                     for sha in both)))
            sh(specs, "add", "-A")
            sh(specs, "commit", "-qm", "the ledger")
            return []
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, specs, r, code = outside_run(
                tmp, made, "Never print: golden/private.md\n"
                + ("Review: ledger.md\n" if ledgered else ""))
            assert code == 0 and not r.script
            for role, folder in (("code-reviewer", "review/diff_r1"),
                                 ("doc-writer", "doc_phase")):
                text = (slice_dir / folder / "specs.diff").read_text()
                assert "+golden/card.md now" in text, (role, ledgered)
                assert "private" not in text, (role, ledgered)
                [prompt] = [flat(p) for who, p in r.prompts if who == role]
                assert "`golden/private.md`" in prompt
                assert "changes nothing but paths that plan.md marks never to " \
                    "print, so no file above has it" in prompt


def test_the_paths_a_repos_own_phase_never_prints_are_out_of_anothers_commit():
    """P1 landed in Deploy and names a path of it; P2, on the code repo, made a
    commit there too."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Chart", "../Deploy", True, "Never print: keys.txt\n"),
            ("2", "Backend", PROJECT, True)])
        deploy = make_sibling(tmp, name="Deploy")
        specs = (Path(tmp) / "specs").resolve()
        for where in (specs, deploy):
            shutil.rmtree(where / ".git", ignore_errors=True)
        for where in (specs, deploy, repo):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init", "--allow-empty")
        start = sh(deploy, "rev-parse", "HEAD")
        landed = commits_there(deploy, "chart.yaml", "keys.txt")
        (deploy / "keys.txt").write_text("another\n")
        (deploy / "chart.yaml").write_text("the backend's\n")
        sh(deploy, "commit", "-qam", "for the backend")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(deploy): "main"},
                   "phases": {
            "1": {"status": "merged", "target": "../Deploy", "landed": {
                "root": str(deploy), "base": start, "head": landed}},
            "2": {"status": "merged", "target": PROJECT, "outside_commits": [
                named(deploy, sh(deploy, "rev-parse", "HEAD"))]}}}
        _, held_out, _, clones = r._write_review_diffs(1, ["2"])
        text = (slice_dir / "review" / "diff_r1" / "Deploy.diff").read_text()
        assert "+the backend's" in text and "another" not in text
        assert "`keys.txt`" in held_out
        assert clones == [], "Deploy has a manifest, so it is swept"


def test_a_commit_outside_the_target_outlives_the_round_that_made_it():
    """A writer that asks, or whose round comes to nothing more, has made it all
    the same; and a phase that made one landed something."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(
            tmp, lambda specs, _: [named(specs, commits_there(
                specs, "golden/card.md"))], outcome="question")
        assert code == 4
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["outside_commits"] == [
            named(specs, sh(specs, "log", "-1", "--format=%H", "--",
                            "golden/card.md"))]
        ps.update(status="merged", landed={
            "root": str(r.repo_root), "base": "HEAD", "head": "HEAD"})
        r.state["phases"]["1"] = ps
        assert not r._landed_empty("1") and r._ledger_gained("1", ps)
        del ps["outside_commits"]
        assert r._landed_empty("1") and not r._ledger_gained("1", ps)


# -- Secret data in the diffs agents read (AIWF-51) ---------------------------
#
# Slice 050 removed five Secrets, and the doc-writer's diff file and the
# reviewer's own `git diff` carried every CA key and password into their
# transcripts. The fakes' diffs are shaped as git writes them, and the blobs
# the redactor reads at both ends of a range come from `FakeGit.blobs`.

SECRET_PATH = "secrets/ca.yaml"
SECRET_TEXT = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
               "type: Opaque\ndata:\n  ca.key: S3CRETKEYVALUE\n"
               "  password: aHVudGVyMg==\n")
SECRET_VALUES = ("S3CRETKEYVALUE", "aHVudGVyMg", "M1DKEYVALUE", "N3WKEYVALUE")


def secret_removal(text=SECRET_TEXT, path=SECRET_PATH):
    """git's diff of `path` deleted, `text` its blob before."""
    lines = text.splitlines()
    return (f"diff --git a/{path} b/{path}\ndeleted file mode 100644\n"
            f"index 1234567..0000000\n--- a/{path}\n+++ /dev/null\n"
            f"@@ -1,{len(lines)} +0,0 @@\n"
            + "".join(f"-{line}\n" for line in lines))


def secret_change(old_value, new_value, path=SECRET_PATH):
    """git's diff of the Secret's `ca.key` changed, and the blobs at either
    end — the hunk's context, as git's would, reaches neither the kind line
    nor the name."""
    old = SECRET_TEXT.replace("S3CRETKEYVALUE", old_value)
    new = SECRET_TEXT.replace("S3CRETKEYVALUE", new_value)
    diff = (f"diff --git a/{path} b/{path}\nindex 1111111..2222222 100644\n"
            f"--- a/{path}\n+++ b/{path}\n@@ -4,5 +4,5 @@ kind: Secret\n"
            "   name: ca-key\n type: Opaque\n data:\n"
            f"-  ca.key: {old_value}\n+  ca.key: {new_value}\n"
            "   password: aHVudGVyMg==\n")
    return diff, old, new


def assert_no_secret_on_disk(slice_dir):
    """No file the run wrote — state, log, bail, report, diffs — holds a
    value."""
    for path in slice_dir.rglob("*"):
        if path.is_file():
            text = path.read_text(errors="replace")
            assert not any(v in text for v in SECRET_VALUES), path


def test_the_doc_phase_diff_stubs_secret_data_and_ignores_itself():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 8 --------\n"
                           " 1 file changed, 8 deletions(-)")
        r.fake_git.diff = secret_removal()
        r.fake_git.blobs = {("base123", SECRET_PATH): SECRET_TEXT}
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert (out_dir / ".gitignore").read_text() == "*\n"
        text = (out_dir / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n\n"
                               f" {SECRET_PATH} | 8 --------\n")
        lines = text.splitlines()
        assert "-[Secret ca-key: 2 data lines]" in lines
        assert "-kind: Secret" in lines and "-data:" in lines
        assert text.endswith("-data:\n-[Secret ca-key: 2 data lines]\n")
        assert ("show", f"base123:{SECRET_PATH}") in [
            c for _, c in r.fake_git.calls]
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("and this file already is that. Every line inside a `kind: "
                "Secret`'s `data:` or `stringData:` is a `[Secret <name>: N "
                "data lines]` stub there: a doc needs no more of it, so never "
                "read it back from git or the files themselves.") \
            in " ".join(prompt.split())
        assert (f"doc phase: 2 Secret data line(s) stubbed in "
                f"{out_dir / 'repo.diff'}") in (slice_dir / "log.txt").read_text()


def test_a_doc_phase_diff_it_cannot_redact_bails_and_writes_none_of_it():
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 5 -----\n"
                           " 1 file changed, 5 deletions(-)")
        r.fake_git.diff = secret_removal(flow)
        r.fake_git.blobs = {("base123", SECRET_PATH): flow}
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "redaction"
        assert bail["question"] is False and bail["phase"] is None
        assert f"{SECRET_PATH} (old side), line 5" in bail["details"]
        assert (f"in base123..abc123 of {repo}; the driver hands no agent a "
                "diff it could not redact") in bail["details"]
        assert "doc-writer" not in [s[0] for s in r.spawned]
        assert not list((slice_dir / "doc_phase").rglob("*.diff"))
        assert_no_secret_on_disk(slice_dir)


def test_a_review_range_with_secret_data_is_handed_over_redacted():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
        r.fake_git.stat = (f" {SECRET_PATH} | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = diff
        r.fake_git.blobs = {("base123", SECRET_PATH): old,
                            ("abc123", SECRET_PATH): new}
        assert run_to_exit(r) == 0
        path = slice_dir / "review" / "diff_r1" / "repo.diff"
        text = path.read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n\n"
                               f" {SECRET_PATH} | 2 +-\n")
        # the section heading git took from the file is dropped
        assert text.splitlines()[-7:] == [
            "@@ -4,5 +4,5 @@", "   name: ca-key", " type: Opaque", " data:",
            "-[Secret ca-key: 1 data line]", "+[Secret ca-key: 1 data line]",
            " [Secret ca-key: 1 data line]"]
        assert_no_secret_on_disk(slice_dir)
        prompt = reviews_of(r)[0]
        assert f"- {repo}: {path} (P1: 1 file changed" in prompt
        assert "`[Secret <name>: N data lines]` stub:\n\n" in prompt
        assert "never to print" not in prompt
        assert (f"slice review 1: P1 in {repo} — 3 Secret data line(s) "
                "stubbed") in (slice_dir / "log.txt").read_text()


def test_a_never_print_path_that_leads_out_of_the_targets_repo_is_refused():
    """Git takes no such path, and a diff that it refuses reads as no change:
    the whole phase was missing from the review's files and the docs' (blocking
    7 of the review of W6b). Every form that git takes is taken."""
    def refused(path, done):
        head = "### P1 — Keys" + " ✅ DONE 2026-12-24" * done
        _, errors = parse_plan(f"{head}\n\nTarget: app\nNever print: {path}\n")
        if errors:
            assert f"P1's `Never print:` names `{path}`" in errors[0]
        return bool(errors)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo = Path(tmp) / "App"
        repo.mkdir()
        sh(repo, "init", "-q")
        sh(repo, "commit", "-q", "--allow-empty", "-m", "init")
        for path, out in (("../specs/golden/private.md", True), ("..", True),
                          ("keys/../../specs/x.md", True), ("/etc/keys", True),
                          ("./keys/x.pem", False), ("keys/", False),
                          ("web/../keys/x.pem", False), ("*.pem", False),
                          ("..keys/x.pem", False), ("keys..pem", False)):
            assert [refused(path, done) for done in (False, True)] == [
                out, out], path
            with (contextlib.suppress(subprocess.CalledProcessError) if out
                  else contextlib.nullcontext()):
                sh(repo, "diff", "HEAD", "--", ".", f":(exclude){path}")
                assert not out, f"git takes {path}"


def test_never_print_paths_are_parsed_held_out_and_given_the_safe_shape():
    phases, errors = parse_plan(
        "### P1 — Keys\n\n**Target:** app\n"
        "**Never print:** `secrets/ca.yaml`, keys/x.pem\n"
        "Never print: later.yaml\n\n"
        "### P2 — None\n\nTarget: app\n")
    assert not errors
    assert [p.never_print for p in phases] == [
        ["secrets/ca.yaml", "keys/x.pem"], None]
    spec = ("--", ".", ":(exclude)secrets/ca.yaml", ":(exclude)keys/x.pem")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[(
            "1", "Keys", PROJECT, False,
            "Never print: secrets/ca.yaml, `keys/x.pem`\n")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00",
                                       path="deploy/app.yaml")
        r.fake_git.stat = (" deploy/app.yaml | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diffs = [diff]
        r.fake_git.blobs = {("base123", "deploy/app.yaml"): old,
                            ("abc123", "deploy/app.yaml"): new}
        assert run_to_exit(r) == 0
        prompt = reviews_of(r)[0]
        flat = " ".join(prompt.split())
        assert ("stub, and these paths, which plan.md marks never to print, "
                "held out of it: `secrets/ca.yaml`, `keys/x.pem`.") in flat
        assert ("with `-- . ':(exclude)secrets/ca.yaml' "
                "':(exclude)keys/x.pem'` in place of `-- <path>`") in flat
        calls = [c for _, c in r.fake_git.calls]
        assert ("diff", "--stat=100", "base123..abc123", *spec) in calls
        assert ("diff", "base123..abc123", *spec) in calls
        assert_no_secret_on_disk(slice_dir)


def test_a_review_range_it_cannot_redact_bails_before_the_reviewer():
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    for blobs, why in (({("base123", SECRET_PATH): flow},
                        f"{SECRET_PATH} (old side), line 5"),
                       ({}, f"{SECRET_PATH} (old side): the blob at base123 "
                            "could not be read")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo)
            r.fake_git.stat = (f" {SECRET_PATH} | 5 -----\n"
                               " 1 file changed, 5 deletions(-)")
            r.fake_git.diff = secret_removal(flow)
            r.fake_git.blobs = blobs
            assert run_to_exit(r) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "redaction" and bail["phase"] == "1"
            assert bail["question"] is False
            assert why in bail["details"]
            assert (f"in base123..abc123 of {repo}; the driver hands no agent "
                    "a diff it could not redact") in bail["details"]
            assert [s[0] for s in r.spawned] == ["code-writer"]
            assert not list((slice_dir / "review").rglob("*.diff"))
            assert_no_secret_on_disk(slice_dir)


# -- the gate, as a writer's dispatch names it --------------------------------
#
# The executor prompts say what the driver's gate runs; the writer runs the
# tests its change touches and hands over.

def test_every_component_gate_hint_says_what_exit_3_means():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = root_components(repo)
        component = r._gate_hint(r._resolve_target(PROJECT), "base123")
        root = r._gate_hint(r._resolve_target("root"), "base123")
        assert component == (
            f": `kc project test --project {PROJECT}` and `kc project lint "
            f"--project {PROJECT}`, and both for every other component the "
            f"phase's diff touches. {gate_commands.NOTHING_RAN_HINT}")
        assert root == (
            ": `kc project test --project root`, and every other component's "
            "own, `--project <c>`, when that runs nothing (exit 3); `kc "
            "project lint --project root`, and bare `kc project lint`, every "
            "component once, when that runs nothing; and both, `--project "
            "<c>`, for every other component the phase's diff touches, but "
            f"nothing twice. {gate_commands.NOTHING_RAN_HINT}")
        assert "Exit 3 is kc's \"nothing ran\"" in gate_commands.NOTHING_RAN_HINT


def test_the_executor_prompts_name_no_gate_wrapper():
    """The writer hands over and stops gating: every executor prompt says
    what the driver's gate will run, and names no `gate` wrapper."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                     V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True, True])
        assert run_to_exit(r) == 0 and not r.script
        writers = [flat(p) for role, p in r.prompts if role == "code-writer"]
        assert len(writers) == 3
        assert writers[0].startswith("Execute phase P1")
        assert writers[1].startswith("The gate for phase P1")
        assert ("Each command is fail-fast and terse, so its output ends at "
                "its first failing statement — there may be more behind it."
                ) in writers[1]
        assert writers[2].startswith(
            "Execute phase P2 of slice 074_test_slice: the driver appended it "
            "for the findings of slice review 1")
        hint = (": `kc project test --project "
                f"{PROJECT}` and `kc project lint --project {PROJECT}`, and "
                "both for every other component the phase's diff touches. "
                f"{gate_commands.NOTHING_RAN_HINT}.")
        assert ("Run the tests your phase's change touches; the driver gates "
                f"the phase after you hand back{hint}") in writers[0]
        assert ("- Write the handover into your verdict: each behaviour you "
                "changed on purpose, with the plan line that asks for it, and "
                "each existing test you expect that change to break. - Append "
                "the phase's done-record") in writers[0]
        assert ("Run the failing tests and the tests your fix touches; the "
                f"driver gates again after you hand back{hint} Commit your "
                "fixes") in writers[1]
        assert "write your verdict, with its handover, to" in writers[1]
        assert ("Run the tests your fixes touch; the driver gates after you "
                f"hand back{hint}") in writers[2]
        for writer in writers:
            assert "gate --detach" not in writer and "gate --wait" not in writer
            assert "gate_spec.json" not in writer
            assert "run the gate yourself" not in writer.lower()
        for template in (run_loop.EXECUTOR_PROMPT,
                         run_loop.EXECUTOR_GATE_FIX_PROMPT,
                         run_loop.EXECUTOR_REVIEW_FIX_PROMPT,
                         kc_session.HEADLESS_WAIT_LINE):
            assert "gate --" not in template and "yourself" not in template


def test_a_spec_repo_phases_dispatch_names_the_spec_check_as_its_gate():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL])
        assert code == 0
        writer = flat(next(p for role, p in r.prompts
                           if role == "code-writer"))
        assert ("the driver gates the phase after you hand back: "
                f"{spec_check_hint(work)}; and `kc project test` and `kc "
                f"project lint` from {work} after it, once this phase adds "
                "`.kubecoder/project.yaml`.") in writer
        assert "own conventions" not in writer
    # a sibling repo with no manifest keeps its own conventions
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp, manifest=False)
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Chart", "../Sibling"))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        writer = flat(next(p for role, p in r.prompts
                           if role == "code-writer"))
        assert (f"after you hand back — but {sib.resolve()} has no kc "
                "manifest, so the driver runs no gate there: test per that "
                "repo's own conventions; if this phase adds "
                "`.kubecoder/project.yaml`, the driver's gate is `kc project "
                f"test` and `kc project lint` from {sib.resolve()}.") in writer
        assert "spec check" not in writer


def test_the_gate_hint_of_a_repo_that_selects_asks_for_the_tests():
    """The writer's dispatch says the gate selects and asks for `tests`, in a
    repo with the switch on alone."""
    for config, selects in ((SELECTING_RC, True), (rc(), False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            r.project_dirs = root_components(repo)
            hint = r._gate_hint(r._resolve_target(PROJECT), "base123")
            assert hint.endswith(f". {gate_commands.SELECTION_HINT}") is selects
            assert ("`tests`" in hint) is selects


# -- a writer that moves the merge base (AIWF-104) ----------------------------
#
# PilotApp slice 020 P3: the writer rebased its branch onto a moved base inside
# its round, and the driver, still on the merge base it took when the phase
# began, gated the frontend suite of the base's own commits — red, and the
# writer handed back blocked. The driver re-takes the merge base at every read.

OLD_MB = "7bfad05c1234" + "5" * 28
NEW_MB = "9fab4cb01234" + "6" * 28
MOVED_LINE = ("[P1] merge base moved 7bfad05c1234 → 9fab4cb01234 — "
              "phase/074-P1 was rebased onto or merged main; the phase's "
              "range is re-taken")


def moves_the_merge_base(to, head=None):
    """A code-writer step's effect: it rebased its branch onto a moved base,
    or merged the base into it — the branch's merge base is now `to`, and
    its head `head` where given."""
    def effect(loop):
        loop.fake_git.merge_base = to
        if head is not None:
            loop.fake_git.head = head
    return effect


def test_a_writer_that_moves_the_merge_base_moves_the_phases_range():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [("code-writer", DONE, moves_the_merge_base(NEW_MB)),
                  V["review_signoff"], *TAIL], [],
            ["frontend/src/App.tsx", "backend/app/api.py"],
            setup=lambda loop: setattr(loop.fake_git, "merge_base", OLD_MB))
        assert code == 0 and not r.script
        # the gate's touched components and the landed record both read
        # the range from the merge base the writer left
        assert [c[-1] for c in gate_diffs(r)] == [f"{NEW_MB}..HEAD"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["landed"]["base"] == NEW_MB
        log = (slice_dir / "log.txt").read_text()
        assert log.count(MOVED_LINE) == 1, log
        # the first read, when the phase began, logged nothing
        assert log.index("[P1] start (") < log.index(MOVED_LINE) \
            < log.index("[P1] gate #1 running (")


def test_a_phase_an_older_plugin_left_in_its_review_merges_at_its_gate():
    """AIWF-290: a phase a plugin before 0.10.145 left mid-review, its gate
    green, merges on resume — the merge re-gates the head — and the slice
    review at the tail reads it whole, at round 1; the round's leftovers go."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["phases"]["1"].update(
            review_rounds=1, reviewed_head="old111", reviewed_base="mb0",
            gate_green_commit="abc123", gate_green_log="x",
            funded=["F1"], unfunded=[])
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0 and not r.script
        assert [s[:3] for s in r.spawned][0] == ("code-reviewer", None, 1)
        assert reviews_of(r)[0].startswith(
            "Review what slice 074_test_slice's phases shipped: P1 in `app`.")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert not {"reviewed_head", "reviewed_base", "funded",
                    "unfunded"} & set(ps)
        assert load_state(slice_dir)["review"]["reviewed"] == ["1"]
        assert ("[P1] left in its per-phase review by an older plugin — it "
                "merges at its gate") in (slice_dir / "log.txt").read_text()


def test_a_merged_phase_an_older_plugin_reviewed_is_taken_as_read():
    """A resume of a run begun on a plugin that reviewed each phase: its
    merged phases with a review round on record were reviewed, and the
    slice review reads only what merged after."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "First", PROJECT, True), ("2", "Second", PROJECT, False)])
        state = resume_state(PROJECT, stage=None)
        state["known_phases"] = ["1", "2"]
        state["phases"]["1"].update(status="merged", review_rounds=1,
                                    reviewed_head="old111")
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        prompt = " ".join(reviews_of(r)[0].split())
        assert prompt.startswith(
            "Review what slice 074_test_slice's phases shipped: P2 in `app`. "
            "The slice's other phases (P1) were reviewed already")
        assert load_state(slice_dir)["review"]["reviewed"] == ["1", "2"]


# -- a spec-repo phase naming the slice tree (AIWF-168) -----------------------
#
# PilotApp slice 037's P17 had the run edit the slice's own slice.md, and the
# driver takes every change a spec-repo phase makes under `slices/` back out
# at its merge: a criterion no run could earn, caught only by the plan review.

def test_a_dry_run_lists_a_spec_repo_phase_that_names_the_slice_tree():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs_target = specs_as_target(tmp)
        named = "`slices/074_test_slice/slice.md` drops the clause.\n"
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Done", specs_target, done=True, body=named)
            + "\n" + phase_section("2", "Code", PROJECT, body=named)
            + "\n" + phase_section("3", "Its record", specs_target,
                                   body=named)
            + "\n" + phase_section("4", "Read it", specs_target,
                                   body="Per `slices/074_test_slice/slice.md:"
                                        "12`, `decisions.md` gains a row.\n"))
        loop = RunLoop(slice_dir, resume=False)
        loop._spec_root = (Path(tmp) / "specs").resolve()
        rc_, out, err = dry_run_from(loop, repo)
        assert rc_ == 2
        assert "plan problems:" in err
        # the one pending spec-repo phase that plans a change there
        assert ("  - phase P3: its text names "
                "`slices/074_test_slice/slice.md`, under the spec repo's "
                "slice tree — the driver takes every change a spec-repo "
                "phase makes under `slices/` back out at its merge") in err
        assert "phase P1:" not in err and "phase P2:" not in err
        assert "phase P4:" not in err


# -- a red phase gate: measured, then the test-fixer, then the writer --------
#
# The code-writer no longer gates itself. A red gate is measured by the
# driver — the red commands again on the tree, and once on the merge base —
# and goes to the Sonnet test-fixer with that measurement and the writer's
# handover; only what the fixer hands back as issues reaches an Opus round.

def fixer_rows(slice_dir):
    return [h for h in load_state(slice_dir)["history"]
            if h["role"] == "test-fixer"]


def test_red_gate_spawns_fresh_executor_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], FIXER_ISSUES,   # initial, the fixer,
                  V["exec_done"], V["review_signoff"], *TAIL]   # gate fix
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        # the gate, the measurement's re-gate, the gate after the fix round
        assert r.gate_calls == [("1", False), ("1", False), ("1", True)]
        fix_prompt = [p for role, p in r.prompts if role == "code-writer"][1]
        assert "gate_r1.log" in fix_prompt and "red" in fix_prompt
        assert "without weakening" in fix_prompt
        state = load_state(slice_dir)
        assert state["phases"]["1"]["gate_fix_rounds"] == 1
        assert state["phases"]["1"]["executor_rounds"] == 2


def test_gate_fix_cap_bails_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        cap = driver_config.GATE_FIX_CAP
        script = [V["exec_done"]] + [FIXER_ISSUES, V["exec_done"]] * cap
        r = ScriptedLoop(slice_dir, script, gates=[False] * (cap + 1),
                         repo_root=repo)
        assert run_to_exit(r) == 3
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "gate_red"
        assert bail["phase"] == "1"
        assert not bail["question"]
        assert f"after {cap} gate-fix rounds" in bail["details"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == cap
        assert [m["round"] for m in ps["measurements"]] == [1, 2, 3]
        # the fixer and the writer of every round are told which round
        # it is of the cap, and what a red after the last one does
        for role in ("test-fixer", "code-writer"):
            fixes = [flat(p) for who, p in r.prompts if who == role]
            fixes = fixes[1:] if role == "code-writer" else fixes
            assert len(fixes) == cap, role
            for n, prompt in enumerate(fixes, 1):
                assert (f"This is gate-fix round {n} of {cap}: a gate still "
                        f"red after round {cap} stops the run.") in prompt, \
                    (role, n)


# -- the change-discipline doc in the dispatches nobody reviews ---------------

# A review reads what the wrap-up, the fixes pass, Acceptance and the
# test-fixers commit late or never, so what the project's change-discipline doc
# forbids of a commit reaches them in their own dispatches or not at all.
def discipline_line(repo):
    return ("This project's change-discipline doc is "
            f"{repo / 'philosophy.md'} — its rules bind this work.")


def test_the_gates_test_fixer_is_told_of_the_change_discipline_doc():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        prompt = fixer_prompt(r)
        assert prompt.startswith("The gate for phase P1 ")
        assert flat(prompt).count(discipline_line(repo)) == 1


def test_the_full_test_runs_fixer_is_told_of_the_change_discipline_doc():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        fixes = (*FIXER_FIXES[:2], lambda loop: (
            fixer_commits()(loop), mends()(loop)))
        r = ScriptedLoop(slice_dir, [V["exec_done"], fixes,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0 and not r.script
        assert flat(fixer_prompt(r)).count(discipline_line(repo)) == 1


def test_the_wrap_up_is_told_of_the_change_discipline_doc():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        [session] = r.wrap_up_sessions
        assert flat(session["prompt"]).count(discipline_line(repo)) == 1


def test_acceptance_is_told_of_the_change_discipline_doc():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        [prompt] = [p for role, p in r.prompts if role == "test-agent"]
        assert flat(prompt).count(discipline_line(repo)) == 1


def test_the_fixes_pass_is_told_of_the_change_discipline_doc():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        [session] = r.wrap_up_sessions
        assert flat(session["prompt"]).count(discipline_line(w.repo)) == 1


def test_a_dispatch_says_nothing_where_the_project_has_no_change_discipline_doc():
    """And no empty line stands where the sentence would."""
    class Bare(dict):
        def __missing__(self, key):
            return f"<{key}>"

    for template in (run_loop.FIXES_PROMPT, run_loop.TEST_PHASE_PROMPT,
                     run_loop.WRAP_UP_PROMPT):
        assert template.count("{philosophy_line}") == 1
        said = template.format_map(Bare(philosophy_line=""))
        assert "\n\n\n" not in said and "philosophy" not in said


def test_a_green_first_gate_dispatches_no_fixer_and_measures_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        assert r.gate_calls == [("1", True)] and r.base_runs == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert "measurements" not in ps and "gate_fix_open" not in ps
        assert not list((slice_dir / "phases" / "P1").glob("measure_r*"))


def test_a_red_the_fixer_fixes_is_gated_again_and_spends_no_writer_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        # the gate, its re-gate (red again), the gate on the fixer's commit
        assert r.gate_calls == [("1", False), ("1", False), ("1", True)]
        # the merge base measured in a worktree of its own, never in the
        # phase's tree
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert (repo, base_add(r)) in r.fake_git.calls
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if "--detach" in c or "base123" in c]
        assert not base_tree(r).exists() and not r.fake_git.worktrees
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == "fixer1"
        assert "gate_fix_open" not in ps
        [m] = ps["measurements"]
        cmd = f"kc project test --project {PROJECT}"
        outputs = slice_dir / "phases" / "P1"
        assert m["round"] == 1 and m["red"] == [cmd]
        assert m["regate"] == {cmd: "red"} and m["base"] == {cmd: "green"}
        assert m["base_sha"] == "base123" and m["older"] is False
        assert m["logs"] == {"gate": str(outputs / "gate_r1.log"),
                             "regate": str(outputs / "gate_r2.log"),
                             "base": str(outputs / "measure_r1_base.log")}
        assert (f"{cmd} on the base\n"
                in (outputs / "measure_r1_base.log").read_text())
        assert m["fixer"] == {
            "verdict": str(outputs / "gate_fixer_result_r1.json"),
            "outcome": "clean", "as": "clean", "summary": "fixed the race",
            "head_before": "abc123", "taken_back": 0}
        # its own history row, the phase's, for the run records and the labeller
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"]) \
            == ("1", 1, "clean")
        assert row["head_before"] == "abc123" and "taken_back" not in row
        # no step of its own, and no why left for the next step
        assert [s["code"] for s in state["progress"]][:2] \
            == ["P1.code", "sweep"]
        assert not (state.get("why_next") or {})
        prompt = flat(fixer_prompt(r))
        assert prompt.startswith(
            "The gate for phase P1 of slice 074_test_slice is red, and you "
            "take it first (branch phase/074-P1).")
        assert (f"`{cmd}` went red in 2 of 2 runs on the tree (the gate and "
                "its re-gate) and green on the merge base base123: the "
                "phase's red. A test the phase added has no run on the base "
                "to compare, and is the phase's by that alone.") in prompt
        assert (f"so do not run `{cmd}` whole yourself: the failing tests "
                "repeated green is your fix holding, and a red lint or check "
                "run over what it flagged.") in prompt
        assert ("The commit before the phase's work is base123: the base "
                "your rule 4 measures against.") in prompt
        assert str(outputs / "gate_fixer_result_r1.json") in prompt
        assert DEBRIEF_ASK in prompt and '"debrief": "<your debrief>"' \
            in fixer_prompt(r)


def test_a_fixers_issues_go_to_the_writers_fix_round_with_its_hand_back():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 2
        [fix] = gate_fix_prompts(r)
        outputs = slice_dir / "phases" / "P1"
        assert ("The driver's measurement: `kc project test --project "
                f"{PROJECT}` went red in 2 of 2 runs on the tree") in fix
        assert ("The test-fixer took this red first and handed it back as "
                "issues: the phase's change broke it. Its verdict is "
                f"{outputs / 'gate_fixer_result_r1.json'}.\n") in fix
        assert f"its output is in {outputs / 'gate_r1.log'}." in flat(fix)
        # the writer's round, not the fixer, gets the why, on its code step
        assert whys(state)["P1.code-2"] \
            == f"The gate went red: kc project test --project {PROJECT}"


def test_a_fixers_clean_with_no_commit_is_the_writers_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        idle = ("test-fixer", {"outcome": "clean", "summary": "green now"})
        r = ScriptedLoop(slice_dir, [V["exec_done"], idle, V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        why = "it answered clean and committed nothing — a re-run to green " \
              "is no fix"
        [fix] = gate_fix_prompts(r)
        assert f"handed it back as issues: {why}. Its verdict is" in fix
        [row] = fixer_rows(slice_dir)
        assert row["outcome"] == "clean" and row["as"] == "issues"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert (m["fixer"]["outcome"], m["fixer"]["as"]) == ("clean", "issues")
        assert f"its `clean` is taken as `issues`: {why}" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixer_that_hands_back_issues_has_its_commits_taken_back():
    def commits_and_hands_back(loop):
        loop.fake_git.head = "fixer2"
        loop.fake_git.ahead["abc123..HEAD"] = "2"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        unsettled = ("test-fixer", {"outcome": "issues",
                                    "summary": "a race in the product"},
                     commits_and_hands_back)
        r = ScriptedLoop(slice_dir, [V["exec_done"], unsettled,
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        [row] = fixer_rows(slice_dir)
        assert row["taken_back"] == 2 and "as" not in row
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["fixer"]["taken_back"] == 2
        assert ("[P1] [test-fixer] the test-fixer answered `issues` and left 2 "
                "commit(s) — taken back: a hand-back that is not clean leaves "
                "no commit") in (slice_dir / "log.txt").read_text()
        assert "issues: a race in the product. Its verdict" \
            in gate_fix_prompts(r)[0]


def test_a_fixer_that_leaves_the_branch_is_checked_back_and_its_clean_is_issues():
    def wanders(loop):
        loop.fake_git.branch_at[str(loop.repo_root)] = "elsewhere"
        loop.fake_git.head = "fixer3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            ("test-fixer", {"outcome": "clean", "summary": "fixed"}, wanders),
            V["exec_done"], V["review_signoff"], *TAIL],
            repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert r.fake_git.branch_at[str(repo)] in ("phase/074-P1", "main")
        calls = [c for root, c in r.fake_git.calls if root == repo]
        back = calls.index(("checkout", "phase/074-P1"),
                           calls.index(base_add(r)) + 1)
        assert ("reset", "--hard", "abc123") in calls[back:]
        assert ("a fix off the phase's branch is none"
                in gate_fix_prompts(r)[0])
        assert "it left " + str(repo) + " on elsewhere, not phase/074-P1" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixers_missing_verdict_is_issues_never_a_bail():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lost = ("test-fixer", {"outcome": "blocked",
                               "summary": "test-fixer wrote no verdict",
                               "_protocol_failure": True})
        r = ScriptedLoop(slice_dir, [V["exec_done"], lost, V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        assert ("issues: it handed back no valid verdict: test-fixer wrote no "
                "verdict. Its verdict is") in gate_fix_prompts(r)[0]


def test_a_fixers_clean_on_a_dirty_tree_takes_the_commit_nudge():
    """The real `_spawn`: the fixer's session, then the commit nudge of a
    `clean` it left uncommitted, in its own session; its history row names
    the transcript the run records and the labeller read."""
    def edits(loop):
        loop.fake_git.dirty = " M tests/test_list.py"

    def commits_it(loop):
        loop.fake_git.dirty = ""
        loop.fake_git.head = "fixer5"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "fixed"},
                   edits),
                  ("test-fixer", "committed", commits_it),   # the nudge
                  V["review_signoff"], *TAIL]
        r = SpawningLoop(slice_dir, script, repo_root=repo,
                         gates=[False, True])
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == "fixer5"
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"]) == ("1", 1, "clean")
        assert row["session"] == "sess-2" and row["transcript"]
        assert "[P1] [test-fixer] committed its leftovers on the nudge" \
            in (slice_dir / "log.txt").read_text()


def test_a_fixers_blocked_bails_blocked_with_its_summary():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        def commits_one(loop):
            loop.fake_git.head = "fixer4"
            loop.fake_git.ahead["abc123..HEAD"] = "1"

        stuck = ("test-fixer", {"outcome": "blocked",
                                "summary": "the harness cannot start"},
                 commits_one)
        r = ScriptedLoop(slice_dir, [V["exec_done"], stuck], repo_root=repo,
                         gates=[False])
        assert run_to_exit(r) == 3 and not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert bail["details"] == "the harness cannot start"
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        assert fixer_rows(slice_dir)[0]["taken_back"] == 1
        assert "gate_fix_open" not in load_state(slice_dir)["phases"]["1"]


PORT_CLASH = ("test-fixer", {"outcome": "blocked",
                             "summary": "port 5432 is taken by the harness"})


def blocked_event(slice_dir):
    """The one event of a test-fixer blocked on a red that passed, and where
    the table sends it."""
    entry, route = the_one_entry(slice_dir)
    assert entry["kind"] == "event"
    assert "port 5432 is taken by the harness" in flat("\n".join(entry["body"]))
    return entry, route


def test_a_fixer_blocked_on_a_gates_red_that_passed_its_re_gate_stops_nothing():
    """PilotApp slice 080's P10 stopped for an hour on a port clash in the test
    harness, its re-gate green (AIWF-335)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], PORT_CLASH,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[True])
        assert run_to_exit(r) == 0 and not r.script
        # the measurement's re-gate is the phase's green: none runs after it
        assert r.gate_calls == [("1", False), ("1", True)]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        assert "gate_fix_open" not in ps
        [m] = ps["measurements"]
        assert (m["older"], m["passed"], m["fixer"]["as"]) \
            == (False, True, "blocked")
        entry, route = blocked_event(slice_dir)
        assert entry["headline"] == (
            f"The test-fixer was blocked on {repo.name}/{PROJECT}'s red in "
            "P1's gate, which then passed, and the run went on")
        # the wrap-up looks whether what blocked it has its card
        assert route == "wrap-up:look"
        shown = entries_in_full(slice_dir)
        for log in ("gate_r1.log", "gate_r2.log"):
            assert str(slice_dir / "phases" / "P1" / log) in shown


def test_a_gates_red_that_passed_alone_has_its_gate_once_more_for_a_blocked_fixer():
    """The failing tests alone are no green of the gate. Red again there, or
    on the tree alone, the fixer's `blocked` stops the run."""
    whole = ["gate", "tree", "base", "gate"]
    for gate, tree, ran, code in (
            ([(1, [T_RACE])], (), whole, 0),
            ([(1, [T_RACE]), (1, [T_RACE])], (), whole, 3),
            ([(1, [T_RACE])], [(1, [T_RACE])], whole[:3], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, ended = listing_run(
                tmp, [V["exec_done"], PORT_CLASH,
                      *([V["review_signoff"], *TAIL] if code == 0 else [])],
                suites=one_suite(gate, tree=tree))
            assert (ended, r.script) == (code, []), ran
            assert [run[1] for run in r.test_runs] == ran
            ps = load_state(slice_dir)["phases"]["1"]
            assert "gate_fix_open" not in ps
            if code == 0:
                assert ps["gate_green_commit"] == r.fake_git.head
                assert ps["gate_green_log"].endswith("gate_r2.log")
                assert T_RACE in blocked_event(slice_dir)[0]["headline"] \
                    + "\n".join(blocked_event(slice_dir)[0]["body"])
                continue
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", "1")
            assert bail["details"].startswith(PORT_CLASH[1]["summary"])
            assert ("gate_r2.log" in bail["details"]) == (ran == whole)
            assert not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"]


def test_a_red_older_than_the_phase_skips_the_fixer_and_asks_for_a_card():
    """Green on the re-gate and red on the merge base: the red was there
    before the phase. No fixer, no writer round; the re-gate's green is the
    phase's gate, and the close-out report asks for the suite's card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        [m] = ps["measurements"]
        assert m["older"] is True and "fixer" not in m
        entry, route = the_one_entry(slice_dir)
        assert entry["kind"] == "defect" and route == "card:author"
        assert entry["headline"] == (
            f"{repo.name}/{PROJECT}'s tests went red on P1's gate and on the "
            "merge base alike, and green on its re-gate")
        assert entry["labels"] == {**red_measurement.FLAKE_LABELS,
                                   "repo": repo.name}
        assert entry["proposal"].startswith("card: make the tests of ")
        shown = entries_in_full(slice_dir)
        outputs = slice_dir / "phases" / "P1"
        for log in ("gate_r1.log", "gate_r2.log", "measure_r1_base.log"):
            assert str(outputs / log) in shown
        assert f"`kc project test --project {PROJECT}`" in shown
        assert "witnessed — P1's gate, gate-fix round 1" in shown


def test_a_red_on_the_base_that_the_re_gate_reproduces_goes_to_the_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True],
                         regates=[False], base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert ("red in 2 of 2 runs on the tree (the gate and its re-gate) and "
                "red on the merge base base123 too, and nothing there or here "
                "names a test that went red: nothing here says whether it is "
                "older than the phase.") in flat(fixer_prompt(r))
        assert "went red on P1's gate and on the merge base alike" \
            not in entries_in_full(slice_dir)


def test_the_fixer_reads_the_phase_section_and_the_writers_handover():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "Sort the list", body="Sort it by name.\n"),
            ("2", "Later")])
        handed = ("code-writer", {"outcome": "done", "summary": "built",
                                  "handover": HANDOVER})
        r = ScriptedLoop(slice_dir, [handed, FIXER_FIXES, V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False, True])
        assert run_to_exit(r) == 0 and not r.script
        prompt = fixer_prompt(r)
        assert ("- The phase's section of the plan:\n"
                "  ### P1 — Sort the list\n\n  Target: app\n\n"
                "  Sort it by name.\n") in prompt
        assert "P2 — Later" not in prompt
        assert ("break:\n  Code-writer round 1:\n"
                "  - changed on purpose: the list sorts by name — the plan "
                "line: P1: sort the list by name\n"
                "  - expected to break: test_list_order — the list sorts by "
                "name\n") in prompt
        assert load_state(slice_dir)["phases"]["1"]["handovers"] == {
            "1": HANDOVER}
    # none, or one off-shape: logged, and the fixer told there is none
    for verdict, why in (({"outcome": "done", "summary": "built"},
                          "its verdict carries none"),
                         ({"outcome": "done", "summary": "built",
                           "handover": {"changed": "sorted"}},
                          "its `changed` is not a list")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict),
                                         FIXER_FIXES, V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, gates=[False, True])
            assert run_to_exit(r) == 0 and not r.script
            assert ("break:\n  (the code-writer gave no handover)\n"
                    in fixer_prompt(r))
            assert load_state(slice_dir)["phases"]["1"]["handovers"] \
                == {"1": None}
            assert ("[P1] code-writer round 1 gave no handover the test-fixer "
                    f"can read — {why}") in (slice_dir / "log.txt").read_text()


def test_the_re_gate_runs_the_red_commands_alone():
    """The measurement's re-gate takes every command the red gate ran green,
    or ran nothing, on the same tree — kc's from `gate_greens` — and runs
    the red ones; the base runs those alone too."""
    frontend, backend = component_argv("frontend"), component_argv("backend")
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [0, 1, 1], ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order][:5] == [
            frontend, lint_argv("frontend"), backend, lint_argv("backend"),
            backend]
        assert r.base_runs == [(backend, base_tree(r))]
        regate = gate_rows(slice_dir)[1]
        assert regate["reused"] == {
            " ".join(frontend): "P1 gate r1",
            " ".join(lint_argv("frontend")): "P1 gate r1",
            " ".join(lint_argv("backend")): "P1 gate r1"}
        assert "— the re-gate of P1 gate r1's red" \
            in (slice_dir / "log.txt").read_text()
    # the spec check, which gate_greens never records, stands from the red
    # gate on the same tree; the repo's own red runs again
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], FIXER_FIXES, V["review_signoff"], *TAIL],
            [0, 1, 1], manifest=True)
        assert code == 0 and not r.script
        ran = [argv for argv, _, _ in r.phase_gate_runs]
        assert ran[:3] == [spec_check_cmd(work).split(), ["kc", "project",
                                                          "test"]] \
            + [["kc", "project", "test"]]
        assert r.base_runs == [(["kc", "project", "test"],
                                base_tree(r, "specs"))]
        assert gate_rows(slice_dir)[1]["reused"][spec_check_cmd(work)] \
            == "P1 gate r1"


# -- the merge base measured in a worktree of its own (AIWF-283) -------------
#
# The base was checked out in the phase's own tree, and the branch checked
# back out after: the gitignored build output the base's run made stayed in
# the tree, and the test-fixer's next preview-mode Playwright run, which
# serves the built `dist/`, measured the base's build (PilotApp slice 072
# P4). It runs in a linked worktree now, set up and removed after.

def base_add(loop, repo="repo", pid="1", sha="base123"):
    """The `git worktree add` of P<pid>'s merge base worktree, locked."""
    reason = (f"slice 074 P{pid}, its merge base's measurement: "
              f"{os.environ.get('KUBECODER_ENVIRONMENT_ID') or '?'} "
              f"{socket.gethostname()} pid {os.getpid()}")
    return ("worktree", "add", "--detach", "--lock", "--reason", reason,
            str(base_tree(loop, repo, pid)), sha)


def watching_the_base(loop):
    """What the merge base's run did, in order — ("setup" | "cmd", cwd,
    whether a worktree stood there) — over the loop's own fakes."""
    seen = []
    setup, run = loop._base_setup_exec, loop._base_exec

    def watched(what, real):
        def call(argv, cwd, log_file, *env):
            seen.append((what, Path(cwd), (Path(cwd) / ".git").is_file()))
            return real(argv, cwd, log_file, *env)
        return call

    loop._base_setup_exec = watched("setup", setup)
    loop._base_exec = watched("cmd", run)
    return seen


def test_the_merge_base_is_measured_in_a_worktree_set_up_and_removed_after():
    """No checkout in the phase's tree: a worktree added detached and locked
    at the merge base from the phase's tree, `kc project setup` run bare in
    it before the command, the command run from it, and the worktree removed
    after — the base's log holding both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        seen = watching_the_base(r)
        assert run_to_exit(r) == 0 and not r.script
        work = base_tree(r)
        assert seen == [("setup", work, True), ("cmd", work, True)]
        assert r.base_setups == [(["kc", "project", "setup"], work)]
        assert r.base_runs == [(component_argv(PROJECT), work)]
        calls = r.fake_git.calls
        add = calls.index((repo, base_add(r)))
        removed = calls.index((repo, ("worktree", "remove", str(work))), add)
        assert calls[removed - 1] == (repo, ("worktree", "unlock", str(work)))
        assert not [c for _, c in calls[add:removed] if c[0] == "checkout"]
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if "--detach" in c or "base123" in c]
        assert not work.exists() and not r.fake_git.worktrees
        assert r.fake_git.branch_at.get(str(work)) == "HEAD"
        cmd = f"kc project test --project {PROJECT}"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {cmd: "green"} and m["older"] is False
        log = (outputs_of(r) / "measure_r1_base.log").read_text()
        assert log.index(f"=== `kc project setup` in {work}, the merge base "
                         "base123's worktree ===\nkc project setup: exit 0\n"
                         "\n=== setup: GREEN ===") \
            < log.index(f"=== `{cmd}` from {work}, on the merge base base123")
        assert (f"[P1] on the merge base base123: `{cmd}` GREEN "
                f"({outputs_of(r) / 'measure_r1_base.log'})") \
            in (slice_dir / "log.txt").read_text()


def test_the_merge_base_worktree_is_removed_when_its_command_times_out():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        stood = []

        def hangs(argv, cwd, log_file, env=None):
            stood.append((Path(cwd) / ".git").is_file())
            raise subprocess.TimeoutExpired(argv, driver_config.GATE_TIMEOUT)

        r._base_exec = hangs
        assert run_to_exit(r) == 0 and not r.script
        assert stood == [True]
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {f"kc project test --project {PROJECT}": "timeout"}
        assert not base_tree(r).exists() and not r.fake_git.worktrees
    # and whatever else ends the run on the base goes through it too
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        target = types.SimpleNamespace(git_root=repo, work_root=repo,
                                       gate_cwd=repo)

        def breaks(argv, cwd, log_file, env=None):
            raise RuntimeError("the driver killed mid-run")

        r._base_exec = breaks
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            try:
                r._base_run("1", target, "base123",
                            [f"kc project test --project {PROJECT}"],
                            Path(tmp) / "base.log")
            except RuntimeError:
                pass
            else:
                raise AssertionError("the run on the base did not raise")
        assert (repo, ("worktree", "remove", str(base_tree(r)))) \
            in r.fake_git.calls
        assert not base_tree(r).exists() and not r.fake_git.worktrees


def test_a_merge_base_setup_that_is_not_green_runs_no_command():
    """A red setup, one timed out and one that cannot start: every command
    `not_run`, none run, the worktree removed, and the log names the base's
    log. Exit 3, a repo that defines no setup, goes on."""
    cmd = f"kc project test --project {PROJECT}"
    for answer, said in (
            (1, "RED (exit 1)"),
            (subprocess.TimeoutExpired(["kc"], kc_environment.SETUP_TIMEOUT),
             f"timed out after {kc_environment.SETUP_TIMEOUT}s"),
            (OSError("kc: not found"), "could not run (kc: not found)")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                         V["review_signoff"], *TAIL],
                             repo_root=repo, gates=[False, True],
                             base_setup_rcs=[answer])
            assert run_to_exit(r) == 0 and not r.script, said
            assert r.base_setups == [(["kc", "project", "setup"],
                                      base_tree(r))]
            assert r.base_runs == []
            m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
            assert m["base"] == {cmd: "not_run"}
            assert "could not be run on the merge base" in fixer_prompt(r)
            assert not base_tree(r).exists() and not r.fake_git.worktrees
            base_log = outputs_of(r) / "measure_r1_base.log"
            assert (f"[P1] `kc project setup` {said} in the merge base "
                    f"base123's worktree {base_tree(r)} (output in "
                    f"{base_log}); `{cmd}` not run on it") \
                in (slice_dir / "log.txt").read_text()
            assert (f"=== setup {said}: no command run on the merge base ==="
                    in base_log.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True],
                         base_setup_rcs=[3])
        assert run_to_exit(r) == 0 and not r.script
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert "=== setup: nothing ran ===" \
            in (outputs_of(r) / "measure_r1_base.log").read_text()


def test_a_merge_base_that_cannot_be_added_as_a_worktree_is_no_measurement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        r.fake_git.fails.add(base_add(r))
        assert run_to_exit(r) == 0 and not r.script
        assert r.base_setups == [] and r.base_runs == []
        cmd = f"kc project test --project {PROJECT}"
        m = load_state(slice_dir)["phases"]["1"]["measurements"][0]
        assert m["base"] == {cmd: "not_run"}
        assert "could not be run on the merge base" in fixer_prompt(r)
        assert (f"[P1] the merge base base123 not checked out in a worktree "
                f"at {base_tree(r)} — git worktree add --detach") \
            in (slice_dir / "log.txt").read_text()
        assert (f"=== the merge base base123 could not be checked out in a "
                f"worktree at {base_tree(r)}: ") \
            in (outputs_of(r) / "measure_r1_base.log").read_text()
        # whatever the add left is removed
        assert (repo, ("worktree", "remove", str(base_tree(r)))) \
            in r.fake_git.calls
        assert not base_tree(r).exists()


def test_a_leftover_merge_base_worktree_is_removed_before_the_add():
    """A killed driver's worktree at the path, or its registration alone
    where the folder is gone, is removed before the worktree is added."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        work = base_tree(r)
        work.mkdir(parents=True)
        (work / "stale").write_text("a killed driver's\n")
        stale = []
        run = r._base_exec

        def looks(argv, cwd, log_file, env=None):
            stale.append((Path(cwd) / "stale").exists())
            return run(argv, cwd, log_file, env)

        r._base_exec = looks
        assert run_to_exit(r) == 0 and not r.script
        assert stale == [False]
        calls = r.fake_git.calls
        assert calls.index((repo, ("worktree", "remove", str(work)))) \
            < calls.index((repo, base_add(r)))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        work = base_tree(r)
        r.fake_git.worktree_list = (f"worktree {work}\nHEAD base123\n"
                                    "detached\nlocked\n")
        assert run_to_exit(r) == 0 and not r.script
        calls = r.fake_git.calls
        assert calls.index((repo, ("worktree", "unlock", str(work)))) \
            < calls.index((repo, base_add(r)))


def test_a_shared_repos_phase_measures_its_merge_base_in_a_worktree_apart():
    """The phase works in its own worktree; the base is measured in another,
    added from the phase's, and the phase's is never checked out."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        gated_specs(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True])
        phase_tree, work = specs_worktree(r), base_tree(r, "specs")
        seen = watching_the_base(r)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0 and not r.script
        assert work != phase_tree
        assert seen == [("setup", work, True), ("cmd", work, True)]
        assert r.base_runs == [(["kc", "project", "test"], work)]
        assert (phase_tree, base_add(r, "specs")) in r.fake_git.calls
        assert (specs, ("worktree", "remove", str(work))) in r.fake_git.calls
        assert not [c for root, c in r.fake_git.calls
                    if c[0] == "checkout" and str(root) in (str(phase_tree),
                                                            str(specs))]
        assert not work.exists() and not r.fake_git.worktrees


def test_a_merge_base_measurement_leaves_no_build_output_of_the_base_in_the_tree():
    """Over real git: the base's run builds a gitignored `dist/`, as
    PilotApp's frontend test does; the phase's tree keeps its own build, on
    its branch, clean, and no worktree is left registered."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        (repo / ".gitignore").write_text("dist/\n")
        (repo / "app.py").write_text("the base's\n")
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        base = sh(repo, "rev-parse", "HEAD")
        sh(repo, "checkout", "-q", "-b", "phase/074-P1")
        (repo / "app.py").write_text("the phase's\n")
        sh(repo, "commit", "-qam", "P1: the work")
        head = sh(repo, "rev-parse", "HEAD")
        (repo / "dist").mkdir()
        (repo / "dist" / "marker").write_text(head)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        ran_on = []

        def builds(argv, cwd, log_file, env=None):
            ran_on.append(sh(cwd, "rev-parse", "HEAD"))
            (Path(cwd) / "dist").mkdir(exist_ok=True)
            (Path(cwd) / "dist" / "marker").write_text(ran_on[-1])
            return 1

        r._base_exec = builds
        cmd = f"kc project test --project {PROJECT}"
        target = types.SimpleNamespace(git_root=repo, work_root=repo,
                                       gate_cwd=repo)
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            outcomes = r._base_run("1", target, base, [cmd],
                                   Path(tmp) / "base.log")
        assert outcomes == {cmd: "red"}
        assert ran_on == [base]
        assert r.base_setups == [(["kc", "project", "setup"], base_tree(r))]
        assert (repo / "dist" / "marker").read_text() == head
        assert (repo / "app.py").read_text() == "the phase's\n"
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "phase/074-P1"
        assert sh(repo, "rev-parse", "HEAD") == head
        assert sh(repo, "status", "--porcelain") == ""
        listed = [line for line in sh(repo, "worktree", "list",
                                      "--porcelain").splitlines()
                  if line.startswith("worktree ")]
        assert listed == [f"worktree {repo.resolve()}"]
        assert not base_tree(r).exists()


# -- a red measured on its failing tests alone (AIWF-314) --------------------
#
# Two more full runs measured every red, 16 to 25 minutes each in PilotApp,
# most of them over one flaky test, and in 5 of 36 the re-run went red on
# another test than the gate's. A project whose test command reads two
# variables lists the tests that went red and runs a list alone; the driver
# then measures on those tests, and by full runs wherever it cannot.

def placements(m, cmd=APP_TEST):
    return [(t["test"], t["tree"], t["base"], t["placed"])
            for t in m["reruns"][cmd]["tests"]]


def test_a_red_gate_is_measured_on_its_failing_tests_alone():
    """The suite runs whole at the gate and at the gate after the fix, never
    for the measurement: the failing test runs alone on the tree and on the
    merge base, red on the tree alone is the phase's, and the fixer is told
    which test and where it was placed."""
    greens = []
    fixes = ("test-fixer", FIXER_FIXES[1], lambda loop: (
        greens.extend(loop.state.get("gate_greens") or ()),
        FIXER_FIXES[2](loop)))
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], fixes, V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_SORT])], tree=[(1, [T_SORT])]))
        assert code == 0 and not r.script
        assert r.test_runs == [(PROJECT, "gate", None),
                               (PROJECT, "tree", [T_SORT]),
                               (PROJECT, "base", [T_SORT]),
                               (PROJECT, "gate", None)]
        assert [h["outcome"] for h in gate_rows(slice_dir)] == ["red", "green"]
        assert "test" not in [g["verb"] for g in greens]
        outputs = outputs_of(r)
        m = measurement(slice_dir)
        assert m["red"] == [APP_TEST] and m["older"] is False
        assert m["full_runs"] == m["regate"] == m["base"] == {}
        assert m["reruns"] == {APP_TEST: {"placed": "phase", "tests": [
            {"test": T_SORT, "tree": "red", "base": "green",
             "placed": "phase"}]}}
        tree_log = outputs / "measure_r1_rerun_tree.log"
        base_log = outputs / "measure_r1_rerun_base.log"
        assert m["logs"] == {"gate": str(outputs / "gate_r1.log"),
                             "regate": None, "base": None,
                             "rerun_tree": str(tree_log),
                             "rerun_base": str(base_log)}
        assert f"{APP_TEST} (tree): exit 1\n" in tree_log.read_text()
        assert f"{APP_TEST} (base): exit 0\n" in base_log.read_text()
        assert not (outputs / "measure_r1_base.log").exists()
        # the base's run in its worktree, set up and removed after
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert r.base_setups == [(["kc", "project", "setup"], base_tree(r))]
        assert not base_tree(r).exists() and not r.fake_git.worktrees
        # each run lists beside its own log, and is given the gate's list
        tests = [env for argv, env in r.envs
                 if argv == component_argv(PROJECT) and env]
        given = str(outputs / f"gate_r1_{PROJECT}_failed-tests.txt")
        assert tests == [
            {"DEV_FAILED_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_rerun_tree_{PROJECT}_failed-tests.txt"),
             "DEV_RERUN_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_rerun_base_{PROJECT}_failed-tests.txt"),
             "DEV_RERUN_TESTS": given},
            {"DEV_FAILED_TESTS": str(
                outputs / f"gate_r2_{PROJECT}_failed-tests.txt")}]
        said = (f"`{APP_TEST}` went red on the gate on 1 test, which the "
                "driver ran again alone on the tree and on the merge base "
                f"base123: `{T_SORT}` red on the tree and green on the merge "
                "base: the phase's red (a test the phase added has no run on "
                "the base to compare, and is the phase's by that alone).")
        assert m["text"] == (
            f"{said} Their output: the gate's in {outputs / 'gate_r1.log'}, "
            f"the failing tests' alone on the tree in {tree_log}, theirs on "
            f"the merge base in {base_log}.")
        assert f"- The driver's measurement: {m['text']}\n" in fixer_prompt(r)
        log = (slice_dir / "log.txt").read_text()
        assert f"[P1] measured: {said}\n" in log
        assert "measured by full runs" not in log
        # both runs in the run records, the base's with its commit
        gates = rec.of(slice_dir) / "gates"
        assert sorted(p.name for p in gates.iterdir()) == [
            "P1_gate_1.json", "P1_gate_2.json", "P1_rerun-base_1.json",
            "P1_rerun-tree_1.json"]
        kept = json.loads((gates / "P1_rerun-tree_1.json").read_text())
        assert (kept["outcomes"], kept["round"], kept["log"]) == (
            {APP_TEST: "red"}, 1, str(tree_log)) and "base_sha" not in kept
        kept = json.loads((gates / "P1_rerun-base_1.json").read_text())
        assert (kept["outcomes"], kept["base_sha"]) == (
            {APP_TEST: "green"}, "base123")


def test_a_red_in_neither_run_alone_goes_to_the_fixer_and_is_no_green():
    """Red only in the whole suite: the fixer takes it, and the green the
    tests came to alone is recorded nowhere, so the gate after the fixer runs
    the suite whole again on the very same tree."""
    greens = []
    fixes = ("test-fixer", FIXER_FIXES[1], lambda loop: (
        greens.append((copy.deepcopy(loop.state.get("gate_greens") or []),
                       loop.state["phases"]["1"].get("gate_green_commit"))),
        FIXER_FIXES[2](loop)))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], fixes, V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_RACE])]))
        assert code == 0 and not r.script
        assert r.test_runs == [(PROJECT, "gate", None),
                               (PROJECT, "tree", [T_RACE]),
                               (PROJECT, "base", [T_RACE]),
                               (PROJECT, "gate", None)]
        [(recorded, commit)] = greens
        assert [g["verb"] for g in recorded] == ["lint"] and commit is None
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "suite_only"
        assert placements(m) == [(T_RACE, "green", "green", "suite_only")]
        assert m["older"] is False and m["fixer"]["as"] == "clean"
        assert (f"`{T_RACE}` red in neither: red only in the whole suite, "
                "which a pass alone does not make green.") in fixer_prompt(r)


def test_a_red_whose_every_test_is_older_gates_whole_once_for_the_phase():
    """Red on the merge base, whichever way it went on the tree: the suite
    runs whole once more, and its green is the phase's gate, no fixer
    dispatched, the close-out entry naming the test."""
    for tree in ((0, []), (1, [T_OLD])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, [V["exec_done"], V["review_signoff"], *TAIL],
                suites=one_suite([(1, [T_OLD])], tree=[tree],
                                 base=[(1, [T_OLD])]))
            assert code == 0 and not r.script
            assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                       "gate"]
            m = measurement(slice_dir)
            assert m["older"] is True and "fixer" not in m
            assert m["reruns"][APP_TEST]["placed"] == "older"
            assert placements(m) == [
                (T_OLD, "red" if tree[0] else "green", "red", "older")]
            assert m["regate"] == {APP_TEST: "green"} and m["base"] == {}
            ps = load_state(slice_dir)["phases"]["1"]
            assert ps["gate_green_commit"] == r.fake_git.head
            # the phase's green is the whole suite's
            assert ps["gate_green_log"] == str(outputs_of(r) / "gate_r2.log")
            [green] = [g for g in load_state(slice_dir)["gate_greens"]
                       if g["verb"] == "test"]
            assert green["run"] == "P1 gate r2"
            entry, route = the_one_entry(slice_dir)
            assert route == "card:author" and entry["headline"] == (
                f"repo/{PROJECT}'s tests went red on P1's gate and on the "
                "merge base alike, and green on its re-gate")
            shown = flat(entries_in_full(slice_dir))
            assert (f"Its failing test was `{T_OLD}`. The driver ran it alone "
                    "on the merge base base123, the commit before the phase's "
                    "work, where it went red too: the red is older than the "
                    "phase. The whole gate then went green again on the "
                    "phase's tree. No test-fixer ran") in shown
            assert ("the merge base's run: "
                    f"{outputs_of(r) / 'measure_r1_rerun_base.log'}") in shown


def test_an_older_red_whose_whole_gate_is_red_again_goes_to_the_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite(
                [(1, [T_OLD]), (1, [T_OLD])], base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate", "gate"]
        m = measurement(slice_dir)
        assert m["older"] is False and m["regate"] == {APP_TEST: "red"}
        assert m["reruns"][APP_TEST]["placed"] == "older"
        prompt = fixer_prompt(r)
        assert (f"`{T_OLD}` red on the merge base: older than the phase by "
                "this measurement. The whole command then ran on the tree "
                "again and came to RED.") in prompt
        assert f"the re-gate's in {outputs_of(r) / 'gate_r2.log'}" in prompt


def test_a_mixed_list_places_each_test_and_the_command_by_the_first():
    """One test of the phase's makes the command the phase's; without one, a
    test red only in the whole suite makes it that; the fixer and the writer
    after it read where each was placed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            suites=one_suite([(1, [T_OLD, T_SORT, T_RACE])],
                             tree=[(1, [T_SORT, T_OLD])],
                             base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "phase"
        assert placements(m) == [
            (T_OLD, "red", "red", "older"),
            (T_SORT, "red", "green", "phase"),
            (T_RACE, "green", "green", "suite_only")]
        # not older as a whole, so no whole gate before the fixer
        assert m["older"] is False and m["regate"] == {}
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        [fix] = gate_fix_prompts(r)
        for prompt in (fixer_prompt(r), fix):
            assert "went red on the gate on 3 tests, which" in prompt
            order = [prompt.index(f"`{T_SORT}` red on the tree and green on"),
                     prompt.index(f"`{T_RACE}` red in neither"),
                     prompt.index(f"`{T_OLD}` red on the merge base: older")]
            assert order == sorted(order)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite([(1, [T_OLD, T_RACE])],
                                         base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["reruns"][APP_TEST]["placed"] == "suite_only"
        assert m["older"] is False and m["regate"] == {}


def full_run_text(slice_dir, base="green"):
    """The text a measurement by full runs has, red on the tree again."""
    outputs = slice_dir / "phases" / "P1"
    return red_measurement.measurement_text(
        [APP_TEST], {APP_TEST: "red"}, {APP_TEST: base}, "base123",
        {"gate": outputs / "gate_r1.log"}).split(" Their output:")[0]


def test_a_red_the_failing_tests_cannot_measure_takes_the_full_runs():
    """No list, an empty one, one over the cap, and a run of the list that
    measured nothing, on the tree or on the merge base: the suite whole
    again on the tree and once on the base, as ever, the reason on record
    and in the log."""
    one, cap = [T_SORT], failed_tests.RERUN_TESTS_CAP
    many = [f"t{n}" for n in range(cap + 1)]
    red, whole = (1, one), ["gate", "whole base"]

    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    left = "left no DEV_FAILED_TESTS list"
    on_tree = "its failing tests alone on the tree "
    on_base = "its failing tests alone on the merge base "
    for gate, tree, base, alone, why in (
            ((1, None), (), (), [], f"the gate's run {left}"),
            ((1, []), (), (), [], "the gate's run went red with an empty "
                                  "DEV_FAILED_TESTS list"),
            ((1, many), (), (), [],
             f"{cap + 1} tests went red, over the cap of {cap}"),
            (red, [(1, None)], (), ["tree"], on_tree + left),
            (red, [(0, None)], (), ["tree"], on_tree + left),
            (red, [(1, [])], (), ["tree"], on_tree + "went red on none of "
                                                     "them"),
            (red, [(1, [T_OLD])], (), ["tree"],
             on_tree + "went red on none of them"),
            (red, [(3, None)], (), ["tree"],
             on_tree + "came to no result: nothing ran"),
            (red, [times_out], (), ["tree"],
             on_tree + "came to no result: timed out"),
            (red, [red], [(0, None)], ["tree", "base"], on_base + left),
            (red, [red], [(1, None)], ["tree", "base"], on_base + left),
            (red, [red], [(1, [T_OLD])], ["tree", "base"],
             on_base + "went red on none of them"),
            (red, [red], [times_out], ["tree", "base"],
             on_base + "came to no result: timed out")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, suites=one_suite([gate, (1, one)], tree=tree,
                                             base=base))
            assert code == 0 and not r.script, why
            assert [run[1] for run in r.test_runs] == [
                "gate", *alone, *whole, "gate"], why
            m = measurement(slice_dir)
            assert m["reruns"] == {} and m["full_runs"] == {APP_TEST: why}
            assert m["regate"] == {APP_TEST: "red"}, why
            assert m["base"] == {APP_TEST: "green"}, why
            assert m["text"].startswith(full_run_text(slice_dir) + " Their")
            assert (f"[P1] `{APP_TEST}` measured by full runs: {why}\n"
                    in (slice_dir / "log.txt").read_text()), why
            assert not base_tree(r).exists() and not r.fake_git.worktrees
    # a list at the cap is still measured alone
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, suites=one_suite([(1, many[:-1])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        assert len(measurement(slice_dir)["reruns"][APP_TEST]["tests"]) == cap


def test_a_base_that_cannot_be_set_up_takes_the_full_runs():
    """The merge base's worktree not set up: no failing test ran there, so
    the red is measured whole, as before, its base run `not_run` where the
    setup is red again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, base_setup_rcs=[1, 1],
            suites=one_suite([(1, [T_SORT]), (1, [T_SORT])],
                             tree=[(1, [T_SORT])]))
        assert code == 0 and not r.script
        m = measurement(slice_dir)
        assert m["full_runs"] == {
            APP_TEST: "its failing tests alone on the merge base came to no "
                      "result: not run"}
        assert m["base"] == {APP_TEST: "not_run"} and m["older"] is False
        assert r.base_runs == []


def test_a_red_lint_beside_a_red_test_is_the_one_run_whole_again():
    """The lint is measured by its full runs; the test, placed on its failing
    tests alone, stands red in the re-gate, which runs its suite no second
    time and takes no green of it."""
    lint = f"kc project lint --project {PROJECT}"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, lint_rcs=[1, 1, 0],
            suites=one_suite([(1, [T_OLD])], base=[(1, [T_OLD])]))
        assert code == 0 and not r.script
        assert [run[1] for run in r.test_runs] == ["gate", "tree", "base",
                                                   "gate"]
        m = measurement(slice_dir)
        assert m["red"] == [APP_TEST, lint]
        assert m["full_runs"] == {
            lint: "it is no `kc project test`, and lists no tests"}
        assert m["regate"] == {lint: "red"} and m["base"] == {lint: "green"}
        assert placements(m) == [(T_OLD, "green", "red", "older")]
        assert m["older"] is False
        assert f"`{lint}` went red in 2 of 2 runs on the tree" in m["text"]
        regate = gate_rows(slice_dir)[1]
        assert regate["outcome"] == "red"
        assert regate["reused"] == {APP_TEST: "P1 gate r1"}
        outputs = outputs_of(r)
        assert (f"`{APP_TEST}` not run: RED in P1 gate r1, measured on its "
                "failing tests alone\n") \
            in (outputs / "gate_r2.log").read_text()
        # one line in the log per command
        log = (slice_dir / "log.txt").read_text()
        assert log.count("[P1] measured: ") == 2
    # the lint alone red: the test's green on that tree stands, whole. And
    # a tree git cannot hash, where no green stands: the red test does
    for tree, tests, runs in ((TREE, (0, []), ["gate"]),
                              (None, (1, [T_OLD]),
                               ["gate", "tree", "base", "gate"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, lint_rcs=[1, 1, 0], tree=tree,
                suites=one_suite([tests]))
            assert code == 0 and not r.script
            assert [run[1] for run in r.test_runs] == runs
            assert measurement(slice_dir)["regate"] == {lint: "red"}


def test_two_red_components_are_each_measured_on_their_own_list():
    """A list per command beside the gate's log; one that lists none takes the
    full runs alone."""
    front, back = (" ".join(component_argv(c)) for c in ("frontend",
                                                         "backend"))
    touched = ["frontend/src/App.tsx", "backend/app/api.py"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, touched, "frontend", split_components, suites={
                **one_suite([(1, [T_RACE])], tree=[(1, [T_RACE])],
                            component="frontend"),
                **one_suite([(1, [T_SORT])], base=[(1, [T_SORT])],
                            component="backend")})
        assert code == 0 and not r.script
        assert r.test_runs[:6] == [
            ("frontend", "gate", None), ("backend", "gate", None),
            ("frontend", "tree", [T_RACE]), ("backend", "tree", [T_SORT]),
            ("frontend", "base", [T_RACE]), ("backend", "base", [T_SORT])]
        assert len(r.base_setups) == 1
        m = measurement(slice_dir)
        assert {c: x["placed"] for c, x in m["reruns"].items()} == {
            front: "phase", back: "older"}
        assert m["older"] is False and m["regate"] == {}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, touched, "frontend", split_components, suites={
                **one_suite([(1, [T_RACE])], component="frontend"),
                **one_suite([(1, None), (0, [])], component="backend",
                            whole_base=[(1, [])])})
        assert code == 0 and not r.script
        assert [run[:2] for run in r.test_runs[2:6]] == [
            ("frontend", "tree"), ("frontend", "base"), ("backend", "gate"),
            ("backend", "whole base")]
        m = measurement(slice_dir)
        assert list(m["reruns"]) == [front] and list(m["full_runs"]) == [back]
        assert m["regate"] == {back: "green"}
        assert m["base"] == {back: "unread"}
        assert m["older"] is False


def test_a_whole_repo_targets_red_is_measured_on_the_bare_commands_list():
    """Its list has no component's name."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, target="../repo", components=root_components,
            setup=lambda loop: (loop.repo_root / ".git").mkdir(),
            suites=one_suite([(1, [T_SORT])], component=None))
        assert code == 0 and not r.script
        assert r.test_runs[:3] == [(None, "gate", None),
                                   (None, "tree", [T_SORT]),
                                   (None, "base", [T_SORT])]
        assert (outputs_of(r) / "gate_r1_failed-tests.txt").is_file()


def test_a_stale_list_of_failed_tests_is_never_read():
    """A file standing where a run is to list its reds is gone before the
    run, at the gate and on the failing tests alone: a run that lists none
    leaves none."""
    def stale(*names):
        def write(loop):
            outputs = outputs_of(loop)
            outputs.mkdir(parents=True, exist_ok=True)
            for name in names:
                (outputs / f"{name}_{PROJECT}_failed-tests.txt").write_text(
                    f"{T_OLD}\n")
        return write

    left = "left no DEV_FAILED_TESTS list"
    for stood, gate, tree, why in (
            ("gate_r1", (1, None), (), f"the gate's run {left}"),
            ("measure_r1_rerun_tree", (1, [T_OLD]), [(1, None)],
             f"its failing tests alone on the tree {left}"),
            ("measure_r1_rerun_base", (1, [T_OLD]), [(1, [T_OLD])],
             f"its failing tests alone on the merge base {left}")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, setup=stale(stood), suites=one_suite(
                    [gate, (1, [T_OLD])], tree=tree, base=[(1, None)]))
            assert code == 0 and not r.script
            assert measurement(slice_dir)["full_runs"] == {APP_TEST: why}


def test_a_project_that_reads_neither_variable_is_measured_as_before():
    """KcExitLoop's project leaves no list: the same commands, rows, base
    run, sentences and older red as before the variables."""
    cmd = APP_TEST
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, FIXED, repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] \
            == [component_argv(PROJECT)] * 3
        assert r.base_runs == [(component_argv(PROJECT), base_tree(r))]
        assert [h["outcome"] for h in gate_rows(slice_dir)] == ["red", "red",
                                                                "green"]
        outputs, m = outputs_of(r), measurement(slice_dir)
        m.pop("fixer")
        assert m == {
            "round": 1, "red": [cmd], "reruns": {},
            "full_runs": {cmd: "the gate's run left no DEV_FAILED_TESTS list"},
            "regate": {cmd: "red"}, "base": {cmd: "green"},
            "passed": False, "base_sha": "base123", "copied": [],
            "older": False,
            "logs": {"gate": str(outputs / "gate_r1.log"),
                     "regate": str(outputs / "gate_r2.log"),
                     "base": str(outputs / "measure_r1_base.log")},
            "text": full_run_text(slice_dir) + " Their output: the gate's in "
                    f"{outputs / 'gate_r1.log'}, the re-gate's in "
                    f"{outputs / 'gate_r2.log'}, the merge base's in "
                    f"{outputs / 'measure_r1_base.log'}."}
        assert not list(outputs.glob("*failed-tests*"))
        assert not list(outputs.glob("*rerun*"))
        assert f"[P1] measured: {m['text']}\n" \
            in (slice_dir / "log.txt").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[1, 0], base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert measurement(slice_dir)["older"] is True
        assert ("The driver ran it again on the same tree, where it went "
                "green, and once on the merge base base123, the commit before "
                "the phase's work, where it went red too: the red is older "
                "than the phase. No test-fixer ran") \
            in flat(entries_in_full(slice_dir))


# -- a whole run on the base that is not the tree's red (AIWF-340) -----------
#
# A base run's red exit alone was read as the tree's red. RecipeImportServer's
# golden suite reads a checkout beside its repo, which the base's worktree has
# not got: it exited before its first test, and slices 003 and 004 each had an
# entry in the close-out report calling a fresh defect older than the phase.

class Printing:
    """A ListingLoop whose test commands print too: `prints` holds the text of
    each command's runs in order, keyed as `suites` is."""

    def __init__(self, slice_dir, script, prints=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.prints = {key: list(texts)
                       for key, texts in (prints or {}).items()}

    def _runs(self, where, argv, cwd, log_file, env):
        rc_ = super()._runs(where, argv, cwd, log_file, env)
        if rc_ is not None and self.test_runs and (
                texts := self.prints.get(self.test_runs[-1][:2])):
            log_file.write(texts.pop(0))
        return rc_


class PrintingLoop(Printing, ListingLoop):
    pass


def test_a_base_run_of_no_test_or_of_other_tests_calls_no_red_older():
    """The re-gate green and the base red, as in RecipeImportServer: with the
    gate's own test red there the phase goes on past an older red; with
    another, on its coverage bar or with none run, the red goes to the
    test-fixer, the measurement says which it was, and the report has no
    entry. Where no run names a test the green re-gate decides, and the
    measurement says that nothing told the two apart."""
    component = PROJECT
    red = kc_said(component, "FAILED", *pytest_red(T_SORT))
    green = kc_said(component, "  OK  ", "==== 88 passed in 80.1s ====")
    for printed, names, outcome, label, said in (
            (red, None, "red", "RED",
             "red on the merge base base123 too: older than the phase by "
             "this measurement."),
            ("", None, "unread", "RED, its tests not named",
             "red on the merge base base123 too, and nothing there or here "
             "names a test that went red: taken as older than the phase."),
            (kc_said(component, "FAILED", *COVERAGE_BAR), None,
             "other_red", "RED, on other tests",
             "on other tests, not on every one that went red here: the "
             "phase's red."),
            (kc_said(component, "FAILED", *GOLDEN_EXIT), None, "no_test_ran",
             "RED with no test run, no measurement",
             "went red on the merge base base123 without a sign that it ran a "
             "test: the phase's red, with no base run to weigh it."),
            (kc_said(component, "FAILED", *pytest_red(T_OLD)), None,
             "other_red", "RED, on other tests",
             "went red on the merge base base123 on other tests, not on every "
             "one that went red here: the phase's red."),
            ("", [T_OLD], "other_red", "RED, on other tests",
             "on other tests, not on every one that went red here: the "
             "phase's red.")):
        # a list over the cap is measured by full runs too, by the two lists
        many = [f"t{n}" for n in range(failed_tests.RERUN_TESTS_CAP + 1)]
        older, silent = outcome in ("red", "unread"), outcome == "unread"
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, [V["exec_done"], V["review_signoff"], *TAIL]
                if older else FIXED, loop=PrintingLoop,
                suites=one_suite(
                    [(1, many if names else None), (0, [] if names else None)],
                    whole_base=[(1, names)]),
                prints={} if names or silent else {
                    (component, "gate"): [red, green],
                    (component, "whole base"): [printed]})
            assert code == 0 and not r.script, outcome
            m = measurement(slice_dir)
            assert m["base"] == {APP_TEST: outcome}
            assert m["regate"] == {APP_TEST: "green"}
            assert m["older"] is older
            assert said in m["text"]
            outputs = outputs_of(r)
            assert f"\n=== on the merge base: {label} ===\n" \
                in (outputs / "measure_r1_base.log").read_text()
            assert (f"[P1] on the merge base base123: `{APP_TEST}` {label} ("
                    in (slice_dir / "log.txt").read_text())
            # the base's whole run is asked for its list as any test run is
            [env] = [env for argv, env in r.envs if env and "measure_r1_base_"
                     in env["DEV_FAILED_TESTS"]]
            assert env == {"DEV_FAILED_TESTS": str(
                outputs / f"measure_r1_base_{component}_failed-tests.txt")}
            entries = flat(entries_in_full(slice_dir))
            assert ("tests went red on P1's gate and on the merge base alike"
                    in entries) is older
            assert len(fixer_rows(slice_dir)) == (0 if older else 1)


def test_a_doc_gates_red_the_last_green_tree_has_not_is_the_commits():
    """The selection's whole run on the last green tree, red there on other
    tests or before it ran one: never older, and the measurement says so."""
    for names, outcome, said in (
            ([T_OLD], "other_red",
             "RED, on other tests on {there}. The red is the commits' "
             "since."),
            (None, "no_test_ran",
             "RED with no test run, no measurement on {there}. Nothing there "
             "weighs it: take it as the commits' since.")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=one_suite(
                [(1, [T_SORT]), (0, [])], component="frontend",
                tree=[(1, [T_SORT])], base=[(1, None)],
                whole_base=[(1, names)]))
            close_out_store.init_report(r.slice_dir)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert not green and ds["measurements"] == [m]
            assert (m["regate"], m["base"], m["passed"], m["older"]) \
                == ("green", outcome, True, False)
            there = (f"{m['base_sha'][:12]}, the tree of its last full green "
                     "(sweep r1)")
            assert said.format(there=there) in m["text"]
            assert entries_in_full(r.slice_dir) == ""


def test_the_failing_tests_alone_on_the_tree_keep_what_they_left():
    """What the red run of the list wrote in test-results/ is copied beside
    its log and named to the fixer after the gate's copies."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = (Path(tmp) / "repo" / "frontend" / gate_output.TEST_RESULTS_DIR
                / "a-spec" / "error-context.md")

        def writes(text):
            return lambda: (suite_writes(1, {spec: text})(), [T_RACE])

        slice_dir, r, code = listing_run(
            tmp, FIXED, target="frontend", components=split_components,
            suites=one_suite([writes("gate")], tree=[writes("alone")],
                             component="frontend"))
        assert code == 0 and not r.script
        kept = [outputs_of(r) / f"{stem}_frontend_test-results"
                for stem in ("gate_r1", "measure_r1_rerun_tree")]
        assert [(k / "a-spec" / "error-context.md").read_text()
                for k in kept] == ["gate", "alone"]
        assert measurement(slice_dir)["copied"] == [str(k) for k in kept]
        assert run_loop.GATE_COPIED_LINE.format(
            paths=f"{kept[0]}, {kept[1]}") in fixer_prompt(r)


def test_a_missing_tool_met_by_the_failing_tests_bails_as_the_re_gate_does():
    class Lost(ListingLoop):
        def _runs(self, where, argv, cwd, log_file, env):
            rc_ = super()._runs(where, argv, cwd, log_file, env)
            if self.test_runs and self.test_runs[-1][1] == "tree":
                log_file.write(CEXEC_MISSING)
            return rc_

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = Lost(slice_dir, [V["exec_done"]], repo_root=repo,
                 suites=one_suite([(1, [T_SORT])], tree=[(1, None)]))
        assert run_to_exit(r) == 4 and not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_tools"
        assert r.base_runs == []


# -- a red sweep after phase gates that ran a selection (AIWF-318) ------------

def test_a_red_sweep_after_gates_that_selected_is_on_record():
    """The command, its tests, the gates that ran it over a selection and its
    re-run's outcome, which is its failing tests' alone where it listed any. A
    suite no phase gate ran says so, one that lists nothing has no tests, a
    red lint is none of it, and a sweep again adds to the record."""
    touched = ["frontend/a.ts", "backend/b.py"]
    front, back, worker = (" ".join(component_argv(c)) for c in (
        "frontend", "backend", "worker"))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], FIXER_UNPLACED, FIXER_UNPLACED, *RED_TAIL],
            touched, setup=lambda lp: ruled_plan(
                lp.slice_dir, "accept root lint — red on the base too",
                body=phase_section("1", "First phase", "frontend")),
            target="frontend", components=split_components, suites={
                ("frontend", "sweep"): [(1, [T_RACE, T_SORT])],
                ("frontend", "sweep alone"): [(1, [T_RACE])],
                ("frontend", "sweep base"): [(1, [T_RACE])],
                ("backend", "sweep"): [(1, None)],
                ("worker", "sweep"): [(1, [T_OLD])]},
            sweep_rcs={("root", "lint"): 1})
        assert code == 0 and not r.script
        assert [s for s in r.selections[2:] if s[2]] == []
        repo = str(r.repo_root)
        assert load_state(slice_dir)["selection_reds"] == [
            {"sweep": 1, "repo": repo, "cmd": front,
             "tests": [T_RACE, T_SORT], "gates": ["P1 gate r1"],
             "rerun": "red", "fixer": "issues"},
            {"sweep": 1, "repo": repo, "cmd": back, "tests": None,
             "gates": ["P1 gate r1"], "rerun": "green", "fixer": "issues"},
            {"sweep": 1, "repo": repo, "cmd": worker, "tests": [T_OLD],
             "gates": [], "rerun": "green", "fixer": "issues"}]
        # the first run lists its reds beside its log and is given no more,
        # and so does the whole re-run of a suite that listed none
        sweeps = slice_dir / "sweeps" / "r1"
        first = [next(env for argv, env in r.kc_envs[4:]
                      if argv == component_argv(c))
                 for c in ("frontend", "backend")]
        assert first == [{"DEV_FAILED_TESTS": str(
            sweeps / f"repo_{c}_test_{c}_failed-tests.txt")}
            for c in ("frontend", "backend")]
        assert [env for argv, env in r.kc_envs[4:]
                if argv == component_argv("backend")][1:] == [
            {"DEV_FAILED_TESTS": str(sweeps / "repo_backend_test_rerun_"
                                              "backend_failed-tests.txt")}]
        assert not [env for argv, env in r.kc_envs if argv[2] != "test" and env]
        row = sweep_row(load_state(slice_dir)["gate_sweep"], "frontend")
        assert row["outcome"] == "red" and row["rerun"]["outcome"] == "red"
        assert set(row) == {"repo", "component", "verb", "outcome", "green",
                            "log", "duration_s", "artifacts", "rerun"}
        log = (slice_dir / "log.txt").read_text()
        assert ("[full test run] repo/frontend test went red after phase gates over a "
                f"selection of it (P1 gate r1): `{T_RACE}`, `{T_SORT}`\n") in log
        assert ("[full test run] repo/backend test went red after phase gates over a "
                "selection of it (P1 gate r1): it listed no tests\n") in log
        assert ("[full test run] repo/worker test went red and no phase gate ran a "
                f"selection of it: `{T_OLD}`\n") in log
        r._note_selection_red(2, row)
        assert [x["sweep"] for x in r.state["selection_reds"]] == [1, 1, 1, 2]


def test_a_sweep_row_that_is_no_test_gone_red_is_not_on_record():
    """A green one, a lint's red, and a red a container's kill cut short."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "log": str(Path(tmp) / "x.log")}
        for over in ({"outcome": "green"}, {"verb": "lint"},
                     {"killed": [{"name": "postgres"}]}):
            r._note_selection_red(1, {**row, **over})
        assert "selection_reds" not in r.state
        r._note_selection_red(1, row)
        assert r.state["selection_reds"] == [
            {"sweep": 1, "repo": str(repo), "cmd": APP_TEST, "tests": None,
             "gates": [], "rerun": None}]


# -- a red suite of the full test run: the test-fixer first (AIWF-318) --------
#
# With the full suites run once, at the sweep, that is where a test the
# slice's change left behind first goes red. A phase for it is about half an
# hour; the test-fixer takes it first, once per suite per run, and only what
# it hands back as the slice's own is a red phase's (red_run.py).

SWEEP_RED = {(PROJECT, "sweep"): [(1, [T_SORT])],
             (PROJECT, "sweep alone"): [(1, [T_SORT])]}
# its re-run's mark, once the commit before the slice placed it
SWEEP_RED_MARK = ("reproduced, the failing tests alone: 1 of 1 red again; 1 "
                  "the slice's")


def sweep_fixer_records(state):
    return [rec for rec in state.get("base_dispatches") or []
            if rec["role"] == "test-fixer"]


class SpawningSelectingLoop(SpawningLoop, SelectingLoop):
    """SelectingLoop with the real `_spawn`, its sessions faked."""


def spawning_selecting(slice_dir, repo, script, resume=False, **kw):
    """One run, or a resume, of a SpawningSelectingLoop: (the loop, its exit
    code)."""
    r = SpawningSelectingLoop(slice_dir, script, repo_root=repo,
                              resume=resume, **kw)
    return r, run_spawning(r)


def run_spawning(r):
    with patched(kc_session, run_kc_session=r.run_kc_session), tree_is(TREE), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(r)


def test_a_sweeps_red_goes_to_the_test_fixer_and_its_fix_is_swept_again():
    """Its `clean` is swept again and reviewed as a green sweep: no phase for
    the red, no generation, no close-out entry."""
    with tempfile.TemporaryDirectory() as tmp:
        active = []
        role, verdict, commits_it = sweep_fix()
        fixer = (role, verdict, lambda lp: (
            active.append([c for c, s in progress_of(lp.state)
                           if s == "active"]), commits_it(lp)))
        handed = ("code-writer", {**DONE, "handover": HANDOVER})
        slice_dir, r, code = selecting_run(
            tmp, [handed, fixer, V["review_signoff"], *TAIL],
            suites=SWEEP_RED)
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "test-fixer", "code-reviewer", "doc-writer",
            "test-agent"]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2 and state["generation"] == 0
        assert state["gate_sweep"]["outcome"] == "green"
        assert state["gate_sweep"]["commits"] == {str(r.repo_root): "fixer1"}
        path = str(slice_dir / "test_fixer_result_r1.json")
        assert sweep_fixer_records(state) == [{
            "role": "test-fixer", "round": 1, "sweep": 1,
            "repo": str(r.repo_root), "component": PROJECT,
            "tests": [T_SORT], "head_before": "abc123", "verdict": path,
            "outcome": "clean", "as": "clean", "summary": "the new order",
            "taken_back": 0, "placed": "in_slice", "target": PROJECT,
            "commits": reported(r.repo_root, "f1" * 20)}]
        assert not {"red_phases", "noted_reds"} & set(state)
        assert state["test_fixer_rounds"] == 1
        [red] = state["selection_reds"]
        assert (red["sweep"], red["tests"], red["rerun"], red["fixer"]) \
            == (1, [T_SORT], "red", "clean")
        [row] = fixer_rows(slice_dir)
        assert (row["phase"], row["round"], row["outcome"],
                row["head_before"]) == (None, 1, "clean", "abc123")
        assert "as" not in row and "taken_back" not in row
        # inside the sweep's own step, and the sweep after it says why
        assert active == [["sweep"]]
        assert [c for c, _ in progress_of(state)] == [
            "P1.code", "sweep", "sweep-2", "review", "wrap-up", "docs",
            "delivery", "acceptance"]
        assert whys(state) == {"sweep-2": (
            "The test-fixer committed in repo on full test run 1's red, so the "
            "full test run is made again")}
        # the review and Acceptance read a green run, nothing beside it
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert f"{PROJECT} test → GREEN" in prompt
            assert "RED" not in prompt.partition("test → GREEN")[0]
            assert "marked noted" not in prompt
        log = (slice_dir / "log.txt").read_text()
        assert (f"[test-fixer] repo/{PROJECT} test: {SWEEP_RED_MARK} — the "
                "test-fixer takes it (r1)\n") in log
        assert (f"[test-fixer] repo/{PROJECT} test → `clean`: the full test "
                "run starts again on its commit\n") in log


def test_the_sweeps_fixer_is_told_the_red_and_what_the_slice_changed():
    with tempfile.TemporaryDirectory() as tmp:
        handed = ("code-writer", {**DONE, "handover": HANDOVER})
        slice_dir, r, code = selecting_run(
            tmp, [handed, sweep_fix(), V["review_signoff"], *TAIL],
            suites=SWEEP_RED)
        assert code == 0
        prompt, repo = fixer_prompt(r), r.repo_root
        text = flat(prompt)
        sweeps = slice_dir / "sweeps" / "r1"
        assert text.startswith(
            "The full test run of slice 074_test_slice, the driver's run of "
            "every suite once the plan's phases have merged, is red on one "
            f"suite, and you take it first. The plan: {slice_dir / 'plan.md'}.")
        assert f"- `{APP_TEST}`, run in {repo} on main, went red" in text
        listed = sweeps / f"repo_{PROJECT}_test_{PROJECT}_failed-tests.txt"
        alone, before = (sweeps / f"repo_{PROJECT}_test_rerun_{where}"
                         for where in ("tree", "base"))
        assert ("What the runs left, copied before anything else ran:\n"
                f"  - the full test run: {sweeps / f'repo_{PROJECT}_test.log'}\n"
                f"  - the tests it listed as red: {listed}\n"
                f"  - its re-run ({SWEEP_RED_MARK}): {alone}.log, its reds in "
                f"{alone}_{PROJECT}_failed-tests.txt\n"
                "  - the same tests on the commit before the slice, base123: "
                f"{before}.log, its reds in "
                f"{before}_{PROJECT}_failed-tests.txt\n"
                "- The driver's measurement: ") in prompt.replace(
                    "What the\n  runs", "What the runs")
        assert ("red again when the driver ran its failing tests alone once "
                "more on the same tree.") in text
        assert f"The tests that run listed as red: `{T_SORT}`." in text
        assert ("ran a selection of the project's tests, never its whole "
                "suites: P1 gate r1 ran part of this one. So this run is "
                "most likely the first of these tests on the slice's work."
                ) in text
        assert (f"expected that to break:\n  P1, on `{PROJECT}`:\n"
                "    Code-writer round 1:\n"
                "    - changed on purpose: the list sorts by name — the plan "
                "line: P1: sort the list by name\n"
                "    - expected to break: test_list_order — the list sorts by "
                "name\n") in prompt
        assert (f"- The slice's work in {repo}, each phase's own:\n"
                "  - P1: git diff base123..abc123\n- The base") in prompt
        assert ("The base your rule 4 measures against is "
                + run_loop.BEFORE_KNOWN.format(
                    sha="base123", base_branch="main") + ".") in text
        assert f"Commit on main in {repo}, the branch the run was on" in text
        assert f"so do not run `{APP_TEST}` whole yourself" in text
        assert str(slice_dir / "test_fixer_result_r1.json") in prompt
        assert f'"commits": [{{"repo": "{repo}",' in prompt
        # where the red is and where its fix belongs, on every hand-back
        assert '"placed": "before_slice" | "in_slice" | "unplaced",' in prompt
        assert (f"It is `{PROJECT}` where the fault is in the suite's own"
                in text)
        assert DEBRIEF_ASK in text and '"debrief": "<your debrief>"' in prompt


def test_the_sweeps_fixer_is_told_what_is_not_on_record():
    """Every merged phase's handover, wherever it landed, and the landed
    ranges in the red's repo alone; a phase with no range on record, no list,
    no gate of that suite, no word of the gates where they do not select, no
    base."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC, phases=[
            ("1", "One", PROJECT, True, "Never print: keys.txt\n"),
            ("2", "Two", "../Sib", True, "Never print: other.txt\n"),
            ("3", "Three", PROJECT, True)])
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        merged = {"status": "merged", "target": PROJECT}
        r.state = {"phases": {
            "1": {**merged, **landed_in(repo, "a1", "a2"),
                  "handovers": {"1": HANDOVER}},
            "2": {**merged, "target": "../Sib",
                  **landed_in(Path(tmp) / "Sib", "b1", "b2")},
            "3": merged, "4": {"status": "pending", "target": PROJECT}}}
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "log": str(Path(tmp) / "t.log")}
        prompt = r._sweep_fixer_prompt(row, "main", {}, None, 1,
                                       Path(tmp) / "v.json")
        assert ("  P2, on `../Sib`:\n    (the code-writer gave no handover)\n"
                f"  P3, on `{PROJECT}`:\n") in prompt
        assert "P4" not in prompt
        assert ("  - P1: git diff a1..a2\n"
                f"  - P3, on `{PROJECT}`: merged with no range on record — "
                "find its commits in `git log`\n") in prompt
        assert "b1..b2" not in prompt and "other.txt" not in prompt
        assert "plan.md marks `keys.txt` never to print. Run" in prompt
        assert "listed as red: it listed none, so read them in its output." \
            in flat(prompt)
        assert "whole suites: none of them ran this one." in flat(prompt)
        # a suite broken wholesale is not listed whole
        many = [f"t{i}" for i in range(failed_tests.RERUN_TESTS_CAP + 3)]
        prompt = r._sweep_fixer_prompt(row, "main", None, many, 1,
                                       Path(tmp) / "v.json")
        assert "phase gates" not in prompt
        assert (f"`{many[-4]}` and 3 more, all in "
                f"{Path(tmp) / f't_{PROJECT}_failed-tests.txt'}.") in prompt
        assert many[-3] not in prompt
        r.state["phases"] = {}
        bare = r._sweep_fixer_prompt(row, "main", None, None, 1,
                                     Path(tmp) / "v.json")
        assert "  - (no phase of the slice landed in it)\n- The base" in bare
        assert run_loop.BEFORE_UNKNOWN.format(base_branch="main") in bare


def test_the_slices_secret_data_reaches_the_sweeps_fixer_stubbed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC,
                                     phases=[("1", "One", PROJECT, True)])
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {"1": {"status": "merged", "target": PROJECT,
                                    **landed_in(repo, "a1", "a2")}}}
        r.fake_git.diff_files = "k8s/ca.yaml"
        r._redact = lambda text, base, head, root, pid=None: ("STUBBED", 2)
        out = Path(tmp) / "r1"
        out.mkdir()
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "log": str(out / "t.log")}
        prompt = r._sweep_fixer_prompt(row, "main", None, None, 4,
                                       Path(tmp) / "v.json")
        assert "STUBBED" in (out / "test_fixer_r4.diff").read_text()
        assert f"{out / 'test_fixer_r4.diff'} holds `git diff --stat`" \
            in flat(prompt)
        assert (f"[test-fixer] handed {out / 'test_fixer_r4.diff'}: 2 Secret "
                "data line(s) stubbed") in (slice_dir / "log.txt").read_text()


def test_a_red_the_sweeps_fixer_hands_back_as_the_slices_becomes_a_red_phase():
    """`issues`, and a `clean` that committed nothing: no commit stays, none
    is credited, and the driver appends a phase whose section carries the
    hand-back. It spends no generation; the sweep after it is green, and the
    slice review reads it with the rest."""
    def commits_two(loop):
        loop.fake_git.head = "fixer2"
        loop.fake_git.ahead["abc123..HEAD"] = "2"

    idle = "it answered clean and committed nothing — a re-run to green is " \
           "no fix"
    for verdict, effect, taken, said in (
            ({"outcome": "issues", "summary": "the product\nsorts wrong"},
             commits_two, 2, "the product sorts wrong"),
            ({"outcome": "clean", "summary": "green now"},
             lambda loop: None, 0, idle)):
        with tempfile.TemporaryDirectory() as tmp:
            verdict.update(placed="in_slice", commits=reported("/r", SHA_A))
            slice_dir, r, code = selecting_run(
                tmp, [V["exec_done"], ("test-fixer", verdict, effect),
                      V["exec_done"], V["review_signoff"], *TAIL],
                suites=SWEEP_RED)
            if taken:
                assert (r.repo_root, ("reset", "--hard", "abc123")) \
                    in r.fake_git.mutations("reset")
            assert code == 0 and not r.script
            assert [(role, phase) for role, phase, *_ in r.spawned][1:4] == [
                ("test-fixer", None), ("code-writer", "2"),
                ("code-reviewer", None)]
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["outcome"], rec["as"], rec["taken_back"],
                    rec["placed"], rec["commits"]) == (
                verdict["outcome"], "issues", taken, "in_slice", [])
            assert state["selection_reds"][0]["fixer"] == "issues"
            [row] = fixer_rows(slice_dir)
            assert row.get("as") == (None if taken else "issues")
            assert row.get("taken_back") == (taken or None)
            log = (slice_dir / "log.txt").read_text()
            assert ("leaves no commit (their tip was fixer2)" in log) \
                is bool(taken)
            assert ("→ `issues`"
                    + ("" if taken else " (it answered `clean`)")
                    + ": it placed the red in_slice\n") in log
            # the phase, its writer's brief, and what the run made of it
            assert state["generation"] == 0 and state["sweep_runs"] == 2
            assert state["gate_sweep"]["outcome"] == "green"
            assert (state["red_phases"]["2"]["target"],
                    state["red_phases"]["2"]["sweep"]) == (PROJECT, 1)
            text = (slice_dir / "plan.md").read_text()
            assert (f"### P2 — Resolve the full test run's red in {PROJECT} "
                    "✅ DONE") in text
            handed = ("- The test-fixer's round (r1) answered "
                      f"`{verdict['outcome']}`"
                      + ("" if taken else ", taken as `issues`")
                      + f": {said}\n")
            assert handed in text
            writer = [p for role, p in r.prompts if role == "code-writer"][1]
            assert handed in writer
            assert "Resolve each red failure-first" in writer
            assert whys(state)["sweep-2"] == (
                f"Follows P2, for full test run 1's red: repo/{PROJECT} test")
            assert state["review"]["reviewed"] == ["1", "2"]
            assert "made by the test-fixer" not in "".join(
                f.read_text() for f in (slice_dir / "doc_phase").glob("*.diff"))


def test_the_sweeps_fixer_leaves_no_commit_on_the_base_it_did_not_settle():
    """Over real git: its commit, its edit and its new file are gone from the
    base branch the sweep ran on, and an ignored file stays."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        (repo / ".gitignore").write_text("cache/\n")
        (repo / "test_a.py").write_text("one\n")
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        head = sh(repo, "rev-parse", "HEAD")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        (repo / "test_a.py").write_text("two\n")
        sh(repo, "commit", "-qam", "a guess")
        (repo / "test_a.py").write_text("three\n")
        (repo / "new.py").write_text("x\n")
        (repo / "cache").mkdir()
        (repo / "cache" / "kept").write_text("x\n")
        fixer = r._check_fixer(None, repo, "main", head,
                               {"outcome": "issues", "summary": "a race"},
                               None, Path(tmp) / "v.json")
        assert (fixer["as"], fixer["taken_back"]) == ("issues", 1)
        assert sh(repo, "rev-parse", "main") == head
        assert sh(repo, "status", "--porcelain") == ""
        assert (repo / "test_a.py").read_text() == "one\n"
        assert (repo / "cache" / "kept").exists()
        # a `clean` off the base is none
        sh(repo, "checkout", "-qb", "elsewhere")
        (repo / "test_a.py").write_text("four\n")
        sh(repo, "commit", "-qam", "off the base")
        fixer = r._check_fixer(None, repo, "main", head,
                               {"outcome": "clean", "summary": "fixed"},
                               None, Path(tmp) / "v.json")
        assert fixer["as"] == "issues" and fixer["taken_back"] == 0
        assert "a fix off the branch the full test run was on is none" \
            in fixer["summary"]
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert "[test-fixer] it left " in (slice_dir / "log.txt").read_text()


def test_a_blocked_sweep_fixer_stops_the_run_and_the_resume_sweeps_again():
    """It bails as a phase gate's does, its commit taken back. What blocked it
    is outside the tree, so the resume sweeps again on the same commit: green,
    the run goes on; red again, the suite has its round then, a `blocked` one
    being none, and what that hands back is what the red phase is told."""
    def commits_one(loop):
        loop.fake_git.head = "fixer4"
        loop.fake_git.ahead["abc123..HEAD"] = "1"

    stuck = ("test-fixer", {"outcome": "blocked",
                            "summary": "the harness cannot start"},
             commits_one)
    again = ("test-fixer", {"outcome": "issues", "summary": "a race"})
    for suites, tail in (({}, [V["review_signoff"], *TAIL]),
                         (SWEEP_RED, [again, V["exec_done"],
                                      V["review_signoff"], *TAIL])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = selecting_run(
                tmp, [V["exec_done"], stuck], suites=SWEEP_RED)
            assert code == 3 and not r.script
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", None)
            assert bail["details"] == (
                f"the test-fixer on repo/{PROJECT} test, red in full test run "
                "r1: the harness cannot start")
            assert (r.repo_root, ("reset", "--hard", "abc123")) \
                in r.fake_git.mutations("reset")
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["as"], rec["taken_back"], rec["commits"]) \
                == ("blocked", 1, [])
            assert state["selection_reds"][0]["fixer"] == "blocked"

            r = SelectingLoop(slice_dir, tail, repo_root=r.repo_root,
                              resume=True, suites=suites)
            with tree_is(TREE):
                assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            assert state["sweep_runs"] == (3 if suites else 2)
            assert [(rec["round"], rec["sweep"], rec["as"])
                    for rec in sweep_fixer_records(state)] == [
                (1, 1, "blocked"), *([(2, 2, "issues")] if suites else [])]
            text = (slice_dir / "plan.md").read_text()
            assert "the harness cannot start" not in text
            assert ("- The test-fixer's round (r2) answered `issues`: a race\n"
                    in text) is bool(suites)


def test_a_suite_red_again_after_its_fix_is_a_red_phase_and_another_has_its_round():
    """One round per suite per run: the second sweep's red on the fixed suite
    is a red phase's, told of the round; another suite's gets its own, and a
    phase on its own Target."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(),
                  ("test-fixer", {"outcome": "issues", "summary": "a race"}),
                  V["exec_done"], V["exec_done"], V["review_signoff"],
                  *TAIL],
            target="frontend", components=split_components, suites={
                ("frontend", "sweep"): [(1, [T_SORT]), (1, [T_RACE])],
                ("frontend", "sweep alone"): [(1, [T_SORT]), (1, [T_RACE])],
                ("backend", "sweep"): [(0, []), (1, [T_OLD])],
                ("backend", "sweep alone"): [(1, [T_OLD])]},
            touched=["frontend/a.ts"], tree=None)
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert [(rec["round"], rec["sweep"], rec["component"], rec["as"])
                for rec in sweep_fixer_records(state)] == [
            (1, 1, "frontend", "clean"), (2, 2, "backend", "issues")]
        assert [(red["sweep"], red["cmd"].split()[-1], red.get("fixer"))
                for red in state["selection_reds"]] == [
            (1, "frontend", "clean"), (2, "frontend", None),
            (2, "backend", "issues")]
        assert [(pid, rec["target"], rec["rows"][0]["fixer"])
                for pid, rec in state["red_phases"].items()] == [
            ("2", "frontend", "The test-fixer's round (r1, on full test run "
                              "r1) answered `clean`: the new order"),
            ("3", "backend", "The test-fixer's round (r2) answered `issues`: "
                             "a race")]
        assert state["sweep_runs"] == 3


def test_two_reds_of_one_sweep_have_a_round_each_and_one_sweep_after_them():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(),
                  sweep_fix("f2" * 20, "fixer2"), V["review_signoff"], *TAIL],
            target="frontend", components=split_components, suites={
                (name, where): [(1, [T_SORT])]
                for name in ("frontend", "backend")
                for where in ("sweep", "sweep alone")},
            touched=["frontend/a.ts"])
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert [(rec["component"], rec["head_before"])
                for rec in sweep_fixer_records(state)] == [
            ("frontend", "abc123"), ("backend", "fixer1")]
        assert state["sweep_runs"] == 2


def test_a_red_suite_has_its_fixer_whatever_its_re_run_came_to():
    """A re-run red again, one that passed, that timed out or ran nothing, and
    a row older than re-runs: a pass is no measurement (slice 039), and
    neither is any other. A row a ruling covers, a noted one and a green one
    are no red."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        taken = []
        r._fix_sweep_red = lambda n, row, rec: taken.append(
            row.get("rerun")) or {"as": "clean", "sweep": n}
        r.state = {}
        sweep = {"run": 1, "commits": {str(repo): "before-the-fix"}}
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red"}
        reruns = [{"outcome": "red"}, {"outcome": "green"},
                  {"outcome": "timeout"}, {"outcome": "nothing_ran"}, None]
        for rerun in reruns:
            assert run_loop.red_run.course(
                r, sweep, {**row, "rerun": rerun}) == run_loop.red_run.FIXED
        assert taken == reruns
        rows = [row] * 5
        outcomes = ["accepted", "waived", "noted", "green", "red"]
        r._ruled_rows = lambda *a: [(o, None) for o in outcomes]
        assert len(r._sweep_reds({"results": rows})) == 1


def test_a_flaky_red_has_the_same_round_and_its_fix_is_swept_again():
    """The driver's re-run passed: the fixer has the red all the same, told
    that the pass is no measurement, and its fix is swept as any."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE])],
                    (PROJECT, "sweep alone"): [(0, [])]})
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["as"], rec["round"], rec["tests"]) == ("clean", 1,
                                                           [T_RACE])
        assert state["selection_reds"][0]["fixer"] == "clean"
        assert rec["commits"] == reported(r.repo_root, "f1" * 20)
        assert state["sweep_runs"] == 2 and state["generation"] == 0
        assert not {"noted_reds", "red_phases"} & set(state)
        assert not json.loads((slice_dir / "close-out.json").read_text())[
            "entries"], "a settled flake asks for no card"
        assert ("went red, and " + run_loop.SWEEP_AGAIN_PASSED + ".") \
            in flat(fixer_prompt(r))


def test_a_red_where_the_gates_do_not_select_has_its_fixer_too():
    """Every phase gate ran the whole suite there, and the red still goes to
    the test-fixer first: told nothing of a selection, and `selection_reds`,
    which judges the choice to select, holds nothing of it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            ("app.py",), config=rc(), loop=SelectingLoop, suites=SWEEP_RED,
            tree=None)
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert "selection_reds" not in state
        [rec] = sweep_fixer_records(state)
        assert (rec["as"], rec["sweep"], rec["tests"]) == ("clean", 1,
                                                           [T_SORT])
        assert state["sweep_runs"] == 2
        text = flat(fixer_prompt(r))
        assert f"The tests that run listed as red: `{T_SORT}`. - The" in text
        assert "phase gates" not in text


def test_a_resume_mid_fixer_finishes_the_round_before_anything_sweeps():
    """The run is killed in the sweep's fixer, its commit already on the base:
    the resume reattaches its session under the same number before a sweep
    could replace the red it was on, and only then sweeps again."""
    def killed(loop):
        loop.fake_git.head = "fixer1"
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r1, code = spawning_selecting(
            slice_dir, repo, [V["exec_done"],
                              ("test-fixer", "working", killed)],
            suites=SWEEP_RED)
        assert code == 130 and not r1.script
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert "as" not in rec and rec["head_before"] == "abc123"
        assert state["in_flight"]["session"] == "sess-2"

        r = SpawningSelectingLoop(
            slice_dir, [sweep_fix(repo=repo), V["review_signoff"], *TAIL],
            repo_root=repo, resume=True)
        r.fake_git.head = "fixer1"
        swept_by_then = []
        real = r._check_fixer
        r._check_fixer = lambda *a: (
            swept_by_then.append(r.state["sweep_runs"]), real(*a))[1]
        assert run_spawning(r) == 0 and not r.script
        assert swept_by_then == [1]
        assert ("test-fixer", "sess-2", driver_config.TIMEOUTS["test-fixer"]) \
            in r.session_resumes
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["round"], rec["as"], rec["head_before"],
                rec["commits"]) == (1, "clean", "abc123",
                                    reported(repo, "f1" * 20))
        assert state["selection_reds"][0]["fixer"] == "clean"
        assert state["sweep_runs"] == 2 and state["test_fixer_rounds"] == 1
        # one step and one debrief section for the sweep and its fixer
        code, sweep, again = state["progress"][:3]
        assert (sweep["code"], sweep["state"], sweep["conversations"]) \
            == ("sweep", "done", ["sess-2", "sess-1"])
        assert "conversations" not in again and again["code"] == "sweep-2"
        assert [row[:3] for row in debrief_rows(slice_dir)][1:4] == [
            ("Full test run", 1, "Full test run"),
            ("Full test run", 1, "Test fixer"),
            ("Full test run", 2, "Full test run")]


def test_a_resume_takes_a_fixers_verdict_already_given_and_never_a_second():
    """Killed after the verdict was on disk, then killed once the round was
    ruled on and before the driver acted on it: no session either time. A
    round nothing was dispatched for runs under its own number."""
    def killed(loop):
        loop.fake_git.head = "fixer1"
        raise KeyboardInterrupt

    clean = {"outcome": "clean", "summary": "the new order",
             "commits": reported("/r", SHA_A)}
    for ruled in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
            _, code = spawning_selecting(
                slice_dir, repo, [V["exec_done"],
                                  ("test-fixer", clean, killed)],
                suites=SWEEP_RED)
            assert code == 130
            if ruled:
                state = load_state(slice_dir)
                state["in_flight"] = None
                state["history"].append({
                    "role": "test-fixer", "phase": None, "round": 1,
                    "outcome": "clean", "summary": "the new order",
                    "session": "sess-2", "duration_s": 1, "ts": "t"})
                (slice_dir / "state.json").write_text(json.dumps(state))
            r = SpawningSelectingLoop(slice_dir, [V["review_signoff"], *TAIL],
                                      repo_root=repo, resume=True)
            r.fake_git.head = "fixer1"
            assert run_spawning(r) == 0 and not r.script
            assert "test-fixer" not in [role for role, *_ in r.session_prompts]
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["as"], rec["commits"]) == ("clean", clean["commits"])
            assert state["sweep_runs"] == 2
            [row] = fixer_rows(slice_dir)
            assert row["head_before"] == "abc123"
            assert ("round r1 was over when the run stopped — not dispatched "
                    "again" in (slice_dir / "log.txt").read_text()) is ruled
    # ruled on with no verdict on disk: the protocol failure it was
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        row = {"role": "test-fixer", "phase": None, "round": 1,
               "outcome": "blocked", "summary": "no verdict", "session": "s"}
        r.state = {"history": [row]}
        assert r._ruled_fixer(1) == (
            {"outcome": "blocked", "_protocol_failure": True,
             "summary": "no verdict"}, "s")
        assert r._ruled_fixer(2) is None
        r.state["history"].append({**row, "outcome": "session_limit"})
        assert r._ruled_fixer(1) is None, "it was to be dispatched again"


def test_a_resume_of_a_fixer_never_dispatched_runs_its_round():
    """The halt came between the record and the session: the resume dispatches
    the same round, once, and its commits are credited."""
    with tempfile.TemporaryDirectory() as tmp, halt_file(tmp) as halt:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SpawningSelectingLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                                  suites=SWEEP_RED)
        real = r._sweep_fixer_prompt
        r._sweep_fixer_prompt = lambda *a: (halt.touch(), real(*a))[1]
        assert run_spawning(r) == 7 and not r.script
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert rec["round"] == 1 and "as" not in rec
        halt.unlink()
        r, code = spawning_selecting(
            slice_dir, repo, [sweep_fix(repo=repo), V["review_signoff"],
                              *TAIL], resume=True)
        assert code == 0 and not r.script
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert (rec["round"], rec["as"], rec["commits"]) \
            == (1, "clean", reported(repo, "f1" * 20))
        assert r.session_resumes[0][:2] == ("test-fixer", None)


def test_a_sweep_fixer_out_of_time_is_over_and_its_red_is_a_phases():
    """The timeout bails as any session's does, what the round left taken
    back first; the resume dispatches no second one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        r = SpawningSelectingLoop(
            slice_dir, [V["exec_done"], ("test-fixer", TIMED_OUT)],
            repo_root=repo, suites=SWEEP_RED)
        real = r.run_kc_session

        def commits_first(*args, **kw):
            if r._pending[0] == "test-fixer":
                r.fake_git.head = "fixer9"
                r.fake_git.ahead["abc123..HEAD"] = "1"
            return real(*args, **kw)

        r.run_kc_session = commits_first
        assert run_spawning(r) == 3 and not r.script
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "timeout"
        assert (repo, ("reset", "--hard", "abc123")) \
            in r.fake_git.mutations("reset")
        [rec] = sweep_fixer_records(load_state(slice_dir))
        assert (rec["as"], rec["taken_back"], rec["commits"]) \
            == ("issues", 1, [])
        assert rec["placed"] is None, "nobody measured it"
        r, code = spawning_selecting(
            slice_dir, repo, [V["exec_done"], V["review_signoff"], *TAIL],
            resume=True)
        assert code == 0 and not r.script
        assert ("answered `issues`: no verdict: test-fixer exceeded 3600s"
                in (slice_dir / "plan.md").read_text())
        assert load_state(slice_dir)["sweep_runs"] == 2


def test_a_red_on_record_at_a_stop_gets_its_fixer_on_the_resume():
    """The run is killed once the sweep's red is on record and before anything
    took it: the resume takes that record as it stands, the fixer first."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        with tree_is(TREE), contextlib.redirect_stderr(io.StringIO()):
            r = SelectingLoop(slice_dir, [V["exec_done"]],
                              repo_root=repo, suites=SWEEP_RED)

            def killed(sweep):
                raise KeyboardInterrupt

            r._sweep_reds = killed
            assert run_to_exit(r) == 130
            assert "base_dispatches" not in load_state(slice_dir)
            r = SelectingLoop(slice_dir, [sweep_fix(), V["review_signoff"],
                                          *TAIL], repo_root=repo, resume=True)
            assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2
        assert [(d["role"], d["round"]) for d in state["base_dispatches"]] \
            == [("test-fixer", 1), ("test-agent", 1)]


def test_another_reds_interrupted_session_is_never_this_ones():
    """Every sweep fixer has the one role: a reattach the round on another
    red left, which the run has gone past, is dropped before a new round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites=SWEEP_RED, setup=lambda lp: setattr(lp, "_reattach", {
                "role": "test-fixer", "phase": None, "round": 7,
                "session": "sess-other", "verdict_path": "/elsewhere.json"}))
        assert code == 0
        fixer = next(s for s in r.spawned if s[0] == "test-fixer")
        assert fixer[4] is None, "a session of its own"


def test_the_sweep_fixers_commits_are_the_doc_diffs_and_none_taken_back():
    """In dispatch order, before the acceptance round that followed it, by the
    sha it reported; one the driver took back is credited nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "One", PROJECT, True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1, "sweep": 1, "as": "clean",
             "repo": str(repo), "component": PROJECT,
             "commits": reported(repo, SHA_A)},
            {"role": "test-fixer", "round": 2, "sweep": 2, "as": "issues",
             "repo": str(repo), "component": "other", "commits": []},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True,
                         repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(n) for n in ("p1.py", "fix.py", "c.py")]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
             one_line_diff("fix.py")),
            (SHA_B, "the test agent (acceptance r1)", stat,
             one_line_diff("c.py"))))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"; test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY}; " in prompt
        assert "test-fixer r2" not in prompt


def test_the_phase_gates_switch_never_has_the_doc_gate_or_the_wrap_ups_select():
    """In a repo whose phase gates select, on a phase's own green: every verb
    runs, the test with no variable of a selection. On the fixes pass's
    commits it has none of the driver's; on the wrap-up's it lists its reds,
    which say whose they are. The gates after the full test run have a switch
    of their own (AIWF-345)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        sh(repo, "init", "-q", "-b", "main")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        r = SelectingLoop(slice_dir, [], repo_root=repo)
        r.state = {"history": [], "phases": {}, "bases": {str(repo): "main"}}
        ps = r._phase_state("1")
        ps["named_tests"] = [T_SORT]
        outputs = outputs_of(r)
        outputs.mkdir(parents=True)
        r.project_dirs = {PROJECT: repo}
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                PROJECT: Path(cwd)}):
            assert r._run_gate("1", ps, outputs, r._resolve_target(PROJECT),
                               "base123")[0]
            assert [s[2] for s in r.selections] == [([], [T_SORT])]
            for n, at in enumerate((None, {})):
                r.state["gate_greens"].clear()
                assert RunLoop._run_doc_gate(r, {"gate_runs": n}, at=at)[0]
        listed = slice_dir / f"doc_gate_r2_{PROJECT}_failed-tests.txt"
        assert [env for argv, env in r.kc_envs if argv[2] == "test"][1:] \
            == [None, {"DEV_FAILED_TESTS": str(listed)}]


def test_a_resume_during_the_fixer_gates_again_and_redoes_the_round():
    """The fixer is never reattached: the tree is set aside and reset, the
    gate runs again first, and the banked round is measured again and its
    fixer dispatched afresh — no second round banked."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="gate")
        state["phases"]["1"].update(gate_fix_rounds=1, gate_fix_open=1,
                                    gate_runs=2)
        verdict = slice_dir / "phases" / "P1" / "gate_fixer_result_r1.json"
        state["in_flight"] = {"phase": "1", "role": "test-fixer", "round": 1,
                              "verdict_path": str(verdict),
                              "session": "sess-dead", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [(*FIXER_ISSUES, commits_round(repo)),
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         resume=True, repo_root=repo, gates=[False, True])
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo)
        assert run_to_exit(r) == 0 and not r.script
        fixer = next(s for s in r.spawned if s[0] == "test-fixer")
        assert fixer[2] == 1 and fixer[4] is None, "dispatched afresh"
        assert (repo, ("reset", "--hard", "HEAD")) \
            in r.fake_git.mutations("reset")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1
        assert [m["round"] for m in ps["measurements"]] == [1]
        # what the dead fixer left uncommitted is set aside under its name,
        # and the next writer is told whose it was
        patch = set_aside_dir(slice_dir) / "fixer-r1.patch"
        assert patch.read_text() == DEAD_ROUND_DIFF
        [fix] = gate_fix_prompts(r)
        assert ("The test-fixer of gate-fix round 1 of this phase died with "
                "uncommitted work, and the resume set it aside") in flat(fix)
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] the interrupted test-fixer (gate-fix round 1) is not "
                "reattached — the gate runs again first") in log
        assert "[P1] gate-fix round 1 died before its fix" in log


def test_review_issues_round1_appends_a_fix_phase_and_reviews_it():
    """AIWF-290: round 1's blocking findings fund a fix phase the driver
    appends on the reviewed phases' Target, spending no generation; it runs
    like any phase, and the cycle's round 2 reads what it shipped."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["phases"]["1"]["executor_rounds"] == 1
        assert state["phases"]["2"]["status"] == "merged"
        assert state["generation"] == 0
        rv = state["review"]
        assert (rv["runs"], rv["cycle"], rv["round"]) == (2, 1, 0)
        assert rv["reviewed"] == ["1", "2"]
        assert rv["fix_phases"]["2"] == {
            "review": 1, "cycle": 1, "round": 1, "target": PROJECT,
            "ids": [], "broadcast": [], "appended": True}
        plan = (slice_dir / "plan.md").read_text()
        assert f"### P2 — Resolve slice review 1's findings in {PROJECT}" \
            in plan
        assert plan.index("### P1") < plan.index("### P2")
        section = plan_phases.phase_section_text(plan, "2")
        assert f"Target: {PROJECT}" in section
        assert ("The driver appended this phase for slice review 1 "
                "(`review/code_review_r1.md`): resolve its findings tagged "
                f"blocking in `{PROJECT}`") in flat(section)
        writer = flat([p for role, p in r.prompts if role == "code-writer"][1])
        assert writer.startswith(
            "Execute phase P2 of slice 074_test_slice: the driver appended it "
            f"for the findings of slice review 1 that land in {PROJECT}.")
        assert "resolve every finding tagged blocking." in writer
        first, second = (flat(p) for p in reviews_of(r))
        assert first.startswith(
            "Review what slice 074_test_slice's phases shipped: P1 in `app`.")
        assert second.startswith(
            "Re-review slice 074_test_slice: review 1 found issues")
        assert "What they shipped — P2 in `app` — is this round's subject" \
            in second
        assert ("Verify that every review-1 finding tagged blocking is "
                "actually resolved") in second
        assert [(h["phase"], h["round"], h.get("cycle_round"))
                for h in state["history"] if h["role"] == "code-reviewer"] \
            == [(None, 1, 1), (None, 2, 2)]
        log = (slice_dir / "log.txt").read_text()
        assert "appended fix phase(s) P2 to the plan" in log
        # the cycle runs out before Acceptance
        order = [role for role, *_ in r.spawned]
        assert order == ["code-writer", "code-reviewer", "code-writer",
                         "code-reviewer", "doc-writer", "test-agent"]


def test_findings_across_two_targets_get_a_fix_phase_each():
    """Each funded finding goes to the Target its `target` names; one that
    names none is nudged for once, and still none is the operator's — whose
    `fix once more` funds it in every Target the review read."""
    both = {"app": None, "web": None}

    def dirs(cwd):
        return {name: Path(cwd) for name in both}
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=dirs):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        routed = reviewed(dict(BLOCKER, target="app"),
                          dict(MAJOR, target="`web`"))
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"], routed, V["exec_done"],
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        fixes = load_state(slice_dir)["review"]["fix_phases"]
        assert {pid: (f["target"], f["ids"]) for pid, f in fixes.items()} \
            == {"3": ("app", ["F1"]), "4": ("web", ["F2"])}
        plan = (slice_dir / "plan.md").read_text()
        assert "### P3 — Resolve slice review 1's findings in app" in plan
        assert "### P4 — Resolve slice review 1's findings in web" in plan
    # a finding naming no Target: one nudge, then the operator's question
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=dirs):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"],
            reviewed(dict(BLOCKER, target="app"), MAJOR)], repo_root=repo)
        nudged = []
        r._nudge = lambda prompt, *a, **kw: nudged.append(flat(prompt))
        assert run_to_exit(r) == 4
        [nudge] = nudged
        assert "F2" in nudge and "`app`, `web`" in nudge
        state = load_state(slice_dir)
        assert state["review"]["question"]["asked"] == ["F1", "F2"]
        assert "Slice review 1 funded F2, and its verdict names no Target" \
            in state["review"]["question"]["why"]
        assert not state["review"]["fix_phases"]
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["exec_done"],
                                      V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        fixes = load_state(slice_dir)["review"]["fix_phases"]
        assert {pid: (f["target"], f["ids"], f["broadcast"])
                for pid, f in fixes.items()} == {
            "3": ("app", ["F1"], ["F2"]), "4": ("web", [], ["F2"])}
        web = flat(plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "4"))
        assert "resolve its findings F2 in `web`" in web
        assert "F2 named no Target the driver could route" in web


def test_a_signoff_over_a_raised_finding_funds_its_fix_phase():
    """AIWF-315, PilotApp slice 094: the reviewer signed off with a Major on
    a failing test tagged advisory. The driver funds a fix phase for it, says
    so to the writer, the next review and the log, and leaves the review's
    own record as the reviewer wrote it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], reviewed(RAISED, MINOR, outcome="signoff"),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        fix = state["review"]["fix_phases"]["2"]
        assert (fix["ids"], fix["review"]) == (["F1"], 1)
        first, second = (h for h in state["history"]
                         if h["role"] == "code-reviewer")
        assert first["outcome"] == "signoff"
        assert first["findings"] == [RAISED, MINOR]
        assert first["raised"] == ["F1"] and "raised" not in second
        section = flat(plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2"))
        assert "resolve its findings F1 in `app`" in section
        assert "slice review verifies them." + RAISED_SAID in section
        writer = flat([p for role, p in r.prompts if role == "code-writer"][1])
        assert ("in the close-out report." + RAISED_SAID
                + " The reviewer describes problems;") in writer
        delta = flat(reviews_of(r)[1])
        assert ("Verify that every review-1 finding tagged blocking is "
                "actually resolved") in delta
        assert "do not re-report them." + RAISED_SAID in delta
        assert whys(state)["review-2"] == "the reopened chat lacks its list"
        assert ("slice review 1:" + RAISED_SAID) in (
            slice_dir / "log.txt").read_text()


def test_a_raised_finding_no_target_takes_and_one_refuted_go_the_blocking_way():
    """The nudge for a Target, the question and the refutation read a raised
    finding as they read one tagged blocking."""
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "web": Path(cwd)}):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"],
            reviewed(RAISED, outcome="signoff")], repo_root=repo)
        nudged = []
        r._nudge = lambda prompt, *a, **kw: nudged.append(flat(prompt))
        assert run_to_exit(r) == 4
        assert len(nudged) == 1 and "findings F1 name no Target" in nudged[0]
        question = load_state(slice_dir)["review"]["question"]
        assert question["asked"] == ["F1"]
        assert question["why"].endswith(RAISED_SAID)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            (*reviewed(RAISED, outcome="signoff"), write_review_file()),
            ("code-writer", {"outcome": "done", "summary": "refuted",
                             "refuted": [{"id": "F1",
                                          "evidence": "cannot fail"}]}),
            *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert load_state(slice_dir)["review"]["runs"] == 1
        # a fix phase funded for every finding tagged blocking, with no ids,
        # settles on the raised one as well
        assert r._blocking_ids(1) == {"F1"}


def test_a_round_whose_findings_clear_no_bar_passes_with_them_recorded():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(dict(REVIEW_FINDINGS[0], impact="advisory"),
                           REVIEW_FINDINGS[1]), *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert sorted(state["phases"]) == ["1", "2"]
        assert state["review"]["round"] == 0
        # no session decided it
        assert [role for role, *_ in r.spawned][3:] == [
            "code-reviewer", "doc-writer", "test-agent"]
        report = entries_in_full(slice_dir)
        assert ("### E1 — The slice goes on with slice review 2's findings "
                "unresolved") in report
        assert ("Slice review 2 reported `issues`. From review round 2 on "
                "only a finding tagged blocking on an anchor other "
                "than `none` funds a fix phase, and none of round 2's "
                "findings is one.") in flat(report)
        assert "F1 [Major/advisory]: wrong branch on empty input" in report
        assert "F2 [Minor/advisory]: stale comment" in report
        assert "review/code_review_r2.md" in report
        assert ("**Provenance:** witnessed — the driver's review rule, slice "
                "review 2 (round 2 of its cycle); the review verdict's "
                "findings list in state.json") in report
        assert ("**Consequence:** the findings listed above are in the "
                "slice's tree as the reviewer left them") in report
        assert unresolved_event(slice_dir)["labels"] == dict.fromkeys(
            ("trigger", "impact", "signal"), "unknown")
        log = (slice_dir / "log.txt").read_text()
        assert "slice review 2 funds no fix phase — From review round 2" \
            in log


def test_round_two_funds_a_fix_phase_for_the_findings_that_clear_the_bar():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(ADVISORY, BLOCKER, MINOR), V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert [state["phases"][p]["status"] for p in ("1", "2", "3")] \
            == ["merged"] * 3
        assert state["review"]["fix_phases"]["3"]["ids"] == ["F1"]
        assert "funded" not in state["review"]
        # the fix phase resolves the funded finding and no other
        first_fix, second_fix = [flat(p) for role, p in r.prompts
                                 if role == "code-writer"][1:]
        assert "resolve every finding tagged blocking." in first_fix
        assert ("the driver appended it for the findings of slice review 2 "
                "that land in app. Review round 2 is the last the loop funds "
                "a fix phase from on its own") in second_fix
        assert ("resolve the findings this phase is funded for, F1, and no "
                "other") in second_fix
        # the delta review verifies the funded finding alone
        third = flat(reviews_of(r)[2])
        assert third.startswith("Re-review slice 074_test_slice: review 2")
        assert ("Verify that each review-2 finding the fix phases were funded "
                "for (F1) is actually resolved") in third
        assert "Review 2's other findings are not yours to verify" in third
        # the review after the fix opens with the funded finding's own line
        assert whys(state)["review-3"] == "the empty input corrupts the row"
        # what it did not fund is recorded when the cycle closes
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 2's findings unresolved" \
            in report
        assert ("Slice review 2 reported `issues`. Review round 2 funded fix "
                "phases for F1 alone") in flat(report)
        assert "F2 [Major/advisory]: the limit contradicts R3" in report
        assert "F3 [Minor/advisory]: stale comment" in report
        assert "F1 [Blocker" not in report
        log = (slice_dir / "log.txt").read_text()
        assert "slice review 2 funds fix phases for F1 alone" in log


def test_the_last_round_asks_the_operator_and_fix_once_more_reviews_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        reviews = slice_dir / "review"

        def write_review(loop):
            (reviews / "code_review_r3.md").write_text("# Review r3\n")

        cap = review_funding.REVIEW_ROUND_CAP
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(BLOCKER), V["exec_done"],
                  (*reviewed(ADVISORY, BLOCKER), write_review)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["round"]) == (cap, cap)
        assert rv["question"] == {
            "review": 3, "round": 3, "outcome": "issues",
            "findings": [ADVISORY, BLOCKER], "asked": ["F1"],
            "unfunded": [ADVISORY], "why": rv["question"]["why"],
            "subject": ["3"], "heads": {str(repo): "abc123"}}
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"], bail["question"]) == (
            "review_question", None, True)
        assert bail["attach"] == ["review/code_review_r3.md"]
        assert bail["details"].startswith("Review round 2 is the last")
        assert bail["details"].endswith(
            "\n- F1: the empty input corrupts the row")
        store = asks.load(
            asks.store_of(bail["document"]))
        [ask] = store["entries"]
        assert ask["headline"] == "How the slice goes on after review 3"
        assert [o["label"] for o in ask["options"]] == [
            "Fix once more", "Go on", "Stop the slice"]
        # every review and every fix phase was told the round and the cap
        for n, prompt in enumerate(reviews_of(r), 1):
            assert review_funding.reviewer_round_line(n) in flat(prompt), n
        fixes = [flat(p) for role, p in r.prompts if role == "code-writer"][1:]
        assert len(fixes) == cap - 1
        for n, prompt in enumerate(fixes, 1):
            assert prompt.startswith(
                f"Execute phase P{n + 1} of slice 074_test_slice: the driver "
                f"appended it for the findings of slice review {n} that land "
                f"in app. " + review_funding.writer_round_line(n)), n

        # The operator answered "fix once more": the ruling's words are in
        # the plan, and no `proceed` line. The resume appends the fix phase
        # for F1, never reviews round 3 again; round 4 reviews on.
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        assert [role for role, _ in r2.prompts][:2] == [
            "code-writer", "code-reviewer"]
        fix = flat(r2.prompts[0][1])
        assert fix.startswith(
            "Execute phase P4 of slice 074_test_slice: the driver appended it "
            "for the findings of slice review 3 that land in app. The "
            "operator funded this fix round after review round 3")
        assert "the findings this phase is funded for, F1, and no other" in fix
        assert review_funding.reviewer_round_line(4) in flat(r2.prompts[1][1])
        review = (reviews / "code_review_r3.md").read_text()
        assert "## Operator ruling (post-review-3 question)" in review
        assert "The operator funded one further fix round." in review
        state = load_state(slice_dir)
        rv = state["review"]
        assert rv["question"] is None and rv["runs"] == 4
        assert state["phases"]["4"]["status"] == "merged"
        assert ("the operator funded one further fix round after slice review "
                "3; appending its fix phases") in (
            slice_dir / "log.txt").read_text()
        # the review's finding the operator did not fund is recorded
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 3's findings unresolved" \
            in report
        assert ("The operator funded one further fix round after slice review "
                "3 for F1 alone, and these findings do not clear the bar") \
            in flat(report)
        assert "F2 [Major/advisory]: the limit contradicts R3" in report


def test_a_proceed_ruling_answers_the_review_question_without_a_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], reviewed(BLOCKER, outcome="critical")]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        state = load_state(slice_dir)
        # a critical funds no fix phase, even at round 1
        assert sorted(state["phases"]) == ["1"]
        assert state["review"]["question"]["round"] == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == []      # no review file on disk
        # The operator answered "go on": its machine-readable half is the
        # `proceed` line under `## Driver rulings`.
        ruled_plan(slice_dir, "proceed R1 — the premise holds; ship it",
                   body=phase_section("1", "First phase", done=True))
        r2 = ScriptedLoop(slice_dir, list(TAIL), resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        assert "code-reviewer" not in [role for role, _ in r2.prompts]
        assert "code-writer" not in [role for role, _ in r2.prompts]
        assert load_state(slice_dir)["review"]["question"] is None
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 1's findings unresolved" \
            in report
        assert ("Slice review 1 reported `critical`. Review round 1 reported "
                "`critical`: problems that a fix phase of the loop's own does "
                "not settle, with the slice or its premise, or in a commit "
                "that no later one takes them out of. The operator ruled that "
                "the slice goes on with the findings: `- proceed R1 — the "
                "premise holds; ship it` under plan.md's `## Driver rulings`.") in flat(report)
        assert ("**Provenance:** witnessed — plan.md's `## Driver rulings`: "
                "`- proceed R1 — the premise holds; ship it`, slice review 1 "
                "(round 1 of its cycle)") in report
        log = (slice_dir / "log.txt").read_text()
        assert ("slice review 1 goes on with its findings, as `- proceed R1 "
                "— the premise holds; ship it` rules") in log


def test_a_critical_answered_fix_once_more_goes_on_by_round_twos_rule():
    """The same resume answers a critical at round 1 and a question at the
    last round: fix phases for the findings named, then the next review
    under its own round's rule — round 2's here, which funds a fix phase
    where round 4's would ask again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"],
                                     reviewed(MAJOR, outcome="critical")],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        r2 = ScriptedLoop(slice_dir, [
            V["exec_done"], reviewed(BLOCKER), V["exec_done"],
            V["review_signoff"], *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert not r2.script
        ruling_fix = flat(r2.prompts[0][1])
        assert ("slice review 1 that land in app. Review round 2 is the last "
                "the loop funds a fix phase from on its own") in ruling_fix
        assert "the findings this phase is funded for, F2, and no other" \
            in ruling_fix
        state = load_state(slice_dir)
        assert state["review"]["fix_phases"]["3"]["ids"] == ["F1"]
        assert [(h["round"], h.get("cycle_round")) for h in state["history"]
                if h["role"] == "code-reviewer"] == [(1, 1), (2, 2), (3, 3)]


def test_findings_unreadable_from_round_two_ask_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_issues"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "review_question"
        assert ("Review round 2 reported `issues` with findings the driver "
                "cannot read") in bail["details"]
        question = load_state(slice_dir)["review"]["question"]
        assert (question["review"], question["round"], question["findings"]) \
            == (2, 2, [])
        # fix once more resolves every finding tagged blocking
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert "resolve every finding tagged blocking." \
            in flat(r2.prompts[0][1])


def test_a_proceed_ruling_standing_before_the_question_answers_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "proceed R3 — go on whatever the review says")
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(BLOCKER), V["exec_done"], reviewed(BLOCKER),
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["review"]["question"] is None
        assert "The slice goes on with slice review 3's findings unresolved" \
            in entries_in_full(slice_dir)
        assert not (slice_dir / "bailout.json").exists()


def test_a_proceed_ruling_names_a_slice_review():
    text = ("## Driver rulings\n\n- proceed R1 — ship it\n"
            "- proceed `R2` — ship that too\n- proceed 3 — no R\n"
            "- proceed R1 — again\n- merge P1 — the old kind\n")
    rulings, errors = parse_rulings(text)
    assert [(r.kind, r.target, r.review, r.why) for r in rulings] == [
        ("proceed", "R1", 1, "ship it"), ("proceed", "R2", 2, "ship that too")]
    assert [r.key for r in rulings] == ["proceed R1", "proceed R2"]
    joined = "\n".join(errors)
    assert "`- proceed 3 — no R` is not a driver ruling" in joined
    assert "`- proceed R<n> — <why>`" in joined
    assert "`proceed R1` is ruled twice" in joined
    # the per-phase review's `merge` ruling went with it (AIWF-290)
    assert "`- merge P1 — the old kind` is not a driver ruling" in joined
    assert parse_rulings("## Driver rulings\n\n- prd ../A — go\n")[0][0].review \
        is None
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "proceed R9 — a review not run yet")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r._review_ruling("proceed", 9) is not None
        assert r._review_ruling("proceed", 1) is None
        # a proceed ruling is no target's: no gate, tool or sweep reads it
        assert r._current_rulings() == []


def test_work_landed_after_a_cycle_closed_gets_a_cycle_of_its_own():
    """A phase the acceptance round appends after the review passed is read by
    a review of its own at the next tail, from round 1, before Acceptance
    runs again; the review before it is context."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "owed",
                                  "why": "R2 is owed"},
                   append_phase("2", "Owed work")),
                  V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["cycle"], rv["round"]) == (3, 2, 0)
        assert rv["reviewed"] == ["1", "2", "3"]
        assert rv["fix_phases"]["3"]["cycle"] == 2
        second = flat(reviews_of(r)[1])
        assert second.startswith(
            "Review what slice 074_test_slice's phases shipped: P2 in `app`. "
            "The slice's other phases (P1) were reviewed already; they are "
            "context, not review scope.")
        assert review_funding.reviewer_round_line(1) in second
        assert review_funding.reviewer_round_line(2) in flat(reviews_of(r)[2])


def test_the_slice_review_waits_for_a_full_run_that_holds_no_red():
    """A red is routed first: the test-fixer's round, then the red phase that
    round's hand-back becomes. The review starts on the green run after it,
    and reads that phase with the rest."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(
            slice_dir, [V["exec_done"], FIXER_IN_SLICE,
                        (*V["exec_done"], mends()), V["review_signoff"],
                        *TAIL],
            repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        [prompt] = reviews_of(r)
        assert "RED" not in prompt and f"{PROJECT} test → GREEN" in prompt
        assert "shipped: P1 and P2 in `app`." in flat(prompt)
        assert load_state(slice_dir)["review"]["reviewed"] == ["1", "2"]


def unresolved_event(slice_dir):
    """The store's first entry for findings the slice went on with."""
    return next(e for e in json.loads(
        (slice_dir / "close-out.json").read_text())["entries"]
        if e["headline"].startswith("The slice goes on with slice review"))


def test_review_fix_phase_is_failure_first():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        fix_prompt = flat(r.prompts[2][1])
        assert "witness the failure before changing code" in fix_prompt
        assert "`refuted` list" in fix_prompt
        assert "have no failure to witness" in fix_prompt


def test_all_blocking_refuted_without_code_change_settles_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": REVIEW_FINDINGS},
             write_review_file()),
            ("code-writer",
             {"outcome": "done", "summary": "refuted",
              "refuted": [{"id": "F1",
                           "evidence": "ran the repro; output correct"}]}),
            *TAIL,                       # no second review is spawned
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        rv = state["review"]
        assert (rv["runs"], rv["round"]) == (1, 0)
        assert rv["fix_phases"]["2"]["refuted"] == ["F1"]
        review = (slice_dir / "review" / "code_review_r1.md").read_text()
        assert "Refuted findings (fix phase P2 after review 1)" in review
        assert "F1: ran the repro; output correct" in review
        # The refutation is a Notable event carrying the reviewer's claim,
        # the writer's evidence, and the review file — nothing to chase.
        report = entries_in_full(slice_dir)
        assert "### E1 — Fix phase P2 refuted F1 of slice review 1" in report
        assert '"wrong branch on empty input"' in report
        assert "ran the repro; output correct" in report
        assert "code_review_r1.md" in report
        assert ("**Provenance:** witnessed — code-writer P2, the fix phase "
                "after slice review 1" in report)
        assert "**Consequence:** none the loop acts on" in report
        assert ("review cycle is settled"
                in (slice_dir / "log.txt").read_text())


def test_partial_refutation_funds_the_next_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        two_blocking = [
            REVIEW_FINDINGS[0],
            {"id": "F2", "severity": "Major", "impact": "blocking",
             "category": "functional", "anchor": "contradiction",
             "summary": "contract drift"},
        ]
        script = [
            V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": two_blocking},
             write_review_file()),
            ("code-writer",
             {"outcome": "done", "summary": "fixed F2",
              "refuted": [{"id": "F1", "evidence": "cannot fail"}]}),
            V["review_signoff"],         # review 2 verifies the fix
            *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["review"]["runs"] == 2
        delta_prompt = r.prompts[3][1]
        assert "refutation record" in flat(delta_prompt)
        review = (slice_dir / "review" / "code_review_r1.md").read_text()
        assert "- F1: cannot fail" in review


def test_finding_telemetry_persists_to_history():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "built"}),
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": REVIEW_FINDINGS}),
            ("code-writer",
             {"outcome": "done", "summary": "refuted",
              "refuted": [{"id": "F1", "evidence": "cannot fail"}]}),
            ("doc-writer", {"outcome": "done", "summary": "docs"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        [reviewer_row] = [h for h in state["history"]
                          if h["role"] == "code-reviewer"]
        assert reviewer_row["findings"] == REVIEW_FINDINGS
        assert (reviewer_row["phase"], reviewer_row["round"],
                reviewer_row["cycle_round"]) == (None, 1, 1)
        fix_row = next(h for h in state["history"]
                       if h["role"] == "code-writer" and h["phase"] == "2")
        assert fix_row["refuted"] == [{"id": "F1", "evidence": "cannot fail"}]
        # rows without telemetry stay exactly as before — no empty keys
        first = next(h for h in state["history"]
                     if h["role"] == "code-writer" and h["phase"] == "1")
        assert "findings" not in first and "refuted" not in first
        assert "cycle_round" not in first


def test_executor_question_bails_as_operator_question():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "question",
                                   "summary": "which auth scheme?"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "operator_question"
        assert bail["question"] is True
        assert "which auth scheme?" in bail["details"]


# -- a red suite of the full test run, on its failing tests alone (AIWF-314) --
#
# A red sweep test row was re-run whole, 14 times and 121 minutes in PilotApp.
# Where its run lists the tests that went red, those run alone, on the swept
# tree and, where one goes red again, on the commit before the slice. Where
# none does, the red may be the whole suite's alone, which then runs again.

def suite_steps(sweep, alone=(), base=(), again=(), component=PROJECT):
    """SelectingLoop's `suites` for one suite of the sweep."""
    return {(component, "sweep"): [sweep], (component, "sweep alone"): [*alone],
            (component, "sweep base"): [*base],
            (component, "sweep again"): [*again]}


def swept(tmp, suites, landed=True, components=None, loop=SelectingLoop,
          config=None, **kw):
    """One full test run outside a run, over a slice whose one phase merged
    base123..abc123, or left no range on record: (the slice's folder, the
    loop, its sweep's record, what it announced)."""
    slice_dir, repo = make_slice(tmp, config=config)
    r = loop(slice_dir, [], repo_root=repo, suites=suites, **kw)
    r.state["phases"] = {"1": {
        "status": "merged", "target": PROJECT,
        **(landed_in(repo, "base123", "abc123") if landed else {})}}
    with patched(loop_git, WORKTREE_ROOT=r.worktree_root), tree_is(TREE):
        sweep, out = run_sweep(r, repo, components)
    return slice_dir, r, sweep, out


def red_facts_of(r, sweep, component=PROJECT):
    """What a red phase, the operator's question and a noted red's close-out
    entry say of a red row: (the lines of its runs' files, the driver's
    measurement)."""
    return r._red_facts(sweep_row(sweep, component))


def sweep_base_tree(loop):
    return loop.worktree_root / "repo" / "074-sweep-base"


def test_a_red_suite_of_the_sweep_runs_its_failing_tests_alone():
    """In a repo whose gates select nothing: the suite whole once, its red
    test alone on the same tree, then on the commit before the slice in a
    worktree of the sweep's own. The row says what ran and where the red
    belongs, and no run of the list is a green of the command."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, sweep, out = swept(tmp, suite_steps(
            (1, [T_SORT]), alone=[(1, [T_SORT, "a test it was not given"])]))
        runs = [s[:2] for s in r.selections]
        assert runs == [(PROJECT, "sweep"), (PROJECT, "sweep alone"),
                        (PROJECT, "sweep base")], "never whole again"
        assert r.swept_lists == [(PROJECT, "sweep alone", [T_SORT]),
                                 (PROJECT, "sweep base", [T_SORT])]
        out_dir = slice_dir / "sweeps" / "r1"
        listed, tree_list, base_list = (
            str(out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt")
            for of in ("", "_rerun_tree", "_rerun_base"))
        assert [env for *_, env in r.swept_envs] == [
            {"DEV_FAILED_TESTS": listed},
            {"DEV_FAILED_TESTS": tree_list, "DEV_RERUN_TESTS": listed},
            {"DEV_FAILED_TESTS": base_list, "DEV_RERUN_TESTS": listed}]
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and sweep["outcome"] == "red"
        tree_log, base_log = (out_dir / f"repo_{PROJECT}_test_rerun_{w}.log"
                              for w in ("tree", "base"))
        rerun = row["rerun"]
        assert isinstance(rerun.pop("duration_s"), int)
        assert isinstance(rerun["base"].pop("duration_s"), int)
        assert rerun == {
            "outcome": "red", "log": str(tree_log), "artifacts": [],
            "list": listed, "tests": [
                {"test": T_SORT, "tree": "red", "base": "green",
                 "placed": "phase"}],
            "base": {"sha": "base123", "log": str(base_log)}}
        rerun["duration_s"] = 0
        assert "(sweep alone): exit 1" in tree_log.read_text()
        assert "(sweep base): exit 0" in base_log.read_text()
        assert not (out_dir / f"repo_{PROJECT}_test_rerun.log").exists()
        # the base in a worktree of its own, set up and removed after
        work = sweep_base_tree(r)
        assert r.base_runs == [(component_argv(PROJECT), work)]
        assert r.base_setups == [(["kc", "project", "setup"], work)]
        [(root, add)] = [c for c in r.fake_git.mutations("worktree")
                         if c[1][1] == "add"]
        assert root == r.repo_root and add[-2:] == (str(work), "base123")
        [reason] = r.fake_git.lock_reasons
        assert reason.startswith("slice 074 full test run, its red measured "
                                 "on the commit before the slice: ")
        assert not work.exists() and not r.fake_git.worktrees
        assert (f"=== `{APP_TEST}` from {work}, on the commit before the slice "
                f"base123, the tests in {listed} alone ===\n") \
            in base_log.read_text()
        # no green of the suite: another sweep of the tree runs it whole
        assert {g["verb"] for g in r.state["gate_greens"]} == {"lint", "build"}
        # what the operator, the log and whoever has the red read
        assert f"RED (repo/{PROJECT} test (reproduced, 1 of 1 failing tests " \
               "alone))" in out
        log = (slice_dir / "log.txt").read_text()
        assert (f"[full test run] the failing tests alone on the commit before the "
                f"slice base123: `{APP_TEST}` GREEN ({base_log})\n") in log
        assert (f"[full test run] repo/{PROJECT} test → RED ({SWEEP_RED_MARK}) after "
                "its re-run (") in log
        assert "whole suite runs again" not in log
        evidence, measured = red_facts_of(r, sweep)
        assert evidence == [
            f"- the full test run: {row['log']}",
            f"- the tests it listed as red: {listed}",
            f"- its re-run ({SWEEP_RED_MARK}): {tree_log}, its reds in "
            f"{tree_list}",
            "- the same tests on the commit before the slice, base123: "
            f"{base_log}, its reds in {base_list}"]
        assert measured == (
            f"`{APP_TEST}` went red in the full test run on 1 test, which the driver "
            "ran again alone on the same tree and on base123, the commit "
            f"before the slice: `{T_SORT}` red on the tree and green on that "
            "commit: the slice's red (a test the slice added has no run there "
            "to compare, and is the slice's by that alone).")
        assert run_loop.red_run.placed_by_driver(row) == "in_slice"


@still_clock
def test_a_red_no_test_shows_alone_has_the_whole_suites_re_run():
    """None of the listed tests red again: the whole suite runs again, listing
    its reds, and its outcome is the row's, flaky, reproduced or none. What
    the tests came to alone and which were red again in the suite is kept
    beside it, and nothing runs on the commit before the slice."""
    def times_out(listed=None):
        if listed:
            Path(listed).write_text(f"{T_RACE}\n")
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    flaky, reproduced = ("flaky: passed on re-run",
                         "reproduced in the whole suite")
    for again, outcome, reds, mark, short, runs in (
            ((0, []), "green", [], flaky, "flaky", None),
            ((0, None), "green", None, flaky, "flaky", None),
            # one that passed on its retry is listed, and the suite green
            ((0, [T_SORT]), "green", [T_SORT],
             flaky + ", 1 of 2 tests red again", "flaky",
             f"`{T_SORT}` red in both whole runs; `{T_RACE}` red in the first "
             "only"),
            ((1, [T_OLD, T_RACE]), "red", [T_OLD, T_RACE],
             reproduced + ", 1 of 2 tests red again, 1 new", "reproduced",
             f"`{T_RACE}` red in both whole runs; `{T_SORT}` red in the first "
             f"only; `{T_OLD}` red in the re-run only"),
            ((1, [T_SORT, T_RACE]), "red", [T_SORT, T_RACE],
             reproduced + ", 2 of 2 tests red again", "reproduced",
             f"`{T_RACE}`, `{T_SORT}` red in both whole runs"),
            # the suite's outcome is the command's, whatever it listed
            ((1, []), "red", [], reproduced + ", 0 of 2 tests red again",
             "reproduced", f"`{T_RACE}`, `{T_SORT}` red in the first only"),
            ((1, None), "red", None, reproduced, "reproduced", None),
            (times_out, "timeout", None, "re-run timed out",
             "re-run timed out", None)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, out = swept(tmp, suite_steps(
                (1, [T_RACE, T_SORT]), alone=[(0, [])], again=[again]),
                config=SELECTING_RC)
            assert r.swept_lists == [
                (PROJECT, "sweep alone", [T_RACE, T_SORT])]
            assert r.base_runs == r.base_setups == []
            out_dir = slice_dir / "sweeps" / "r1"
            listed, again_list = (
                out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt"
                for of in ("", "_rerun"))
            assert len(r.swept_envs) == 3
            assert r.swept_envs[-1][2] == {"DEV_FAILED_TESTS": str(again_list)}
            whole, alone = (out_dir / f"repo_{PROJECT}_test_rerun{of}.log"
                            for of in ("", "_tree"))
            row = sweep_row(sweep, PROJECT)
            assert row["outcome"] == "red"
            assert row["rerun"] == {
                "outcome": outcome, "log": str(whole), "duration_s": 0,
                "reds": reds, "artifacts": [], "list": str(listed),
                "tests": [{"test": name, "tree": "green",
                           "placed": "suite_only"}
                          for name in (T_RACE, T_SORT)],
                "alone": {"log": str(alone), "duration_s": 0}}
            evidence, measured = red_facts_of(r, sweep)
            assert evidence == [
                f"- the full test run: {row['log']}",
                f"- the tests it listed as red: {listed}",
                f"- those tests alone, none red again: {alone}",
                f"- its re-run ({mark}; the failing tests alone: 0 of 2 red "
                f"again): {whole}"
                + (f", its reds in {again_list}" if reds else "")], mark
            came_to = {"green": "GREEN", "red": "RED",
                       "timeout": "timed out"}[outcome]
            assert measured == (
                f"`{APP_TEST}` went red in the full test run on 2 tests, which the "
                f"driver ran again alone on the same tree: `{T_RACE}`, "
                f"`{T_SORT}` green alone. The whole suite then ran again: "
                f"{came_to}" + (f", {runs}" if runs else "") + "."), mark
            assert (f"(repo/{PROJECT} test ({short}, 0 of 2 failing tests "
                    "alone))") in out
            log = (slice_dir / "log.txt").read_text()
            assert (f"[full test run] repo/{PROJECT} test: its whole suite runs again: "
                    "none of its 2 failing tests red again alone (0s, "
                    f"{alone})\n") in log
            assert (f"[full test run] repo/{PROJECT} test → RED ({mark}; the failing "
                    "tests alone: 0 of 2 red again) after its re-run (") in log
            # what the whole re-run came to is what everything after reads
            assert run_loop.red_run.passed_again(row) is (outcome == "green")
            assert run_loop.red_run.placed_by_driver(row) is None
            assert r.state["selection_reds"][0]["rerun"] == outcome
            # the tests' green is not the suite's: no gate may take it
            assert {g["verb"] for g in r.state["gate_greens"]} == {"lint",
                                                                  "build"}
    # a list a run left before it was stopped is no run's reds
    with tempfile.TemporaryDirectory() as tmp:
        listed = (Path(tmp) / "specs" / "slices" / "074_test_slice" / "sweeps"
                  / "r1" / f"repo_{PROJECT}_test_rerun_{PROJECT}_"
                           "failed-tests.txt")
        _, _, sweep, _ = swept(tmp, suite_steps(
            (1, [T_RACE]), alone=[(0, [])],
            again=[lambda: times_out(listed)]))
        assert listed.read_text() == f"{T_RACE}\n"
        assert sweep_row(sweep, PROJECT)["rerun"]["reds"] is None


def test_a_red_of_the_whole_suite_alone_goes_to_the_test_fixer_first():
    """Reproduced by the whole re-run: the fixer is told that the tests pass
    alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites=suite_steps((1, [T_RACE]), again=[(1, [T_RACE])]))
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned][:3] == [
            "code-writer", "test-fixer", "code-reviewer"]
        assert load_state(slice_dir)["selection_reds"][0]["fixer"] == "clean"
        prompt = flat(fixer_prompt(r))
        assert "red again when the driver ran it once more on the same" \
            in prompt
        assert flat(f"`{T_RACE}` green alone.") in prompt
        assert flat(sweep_prompts.SWEEP_SUITE_ONLY.format(tests=f"`{T_RACE}`")) \
            in prompt


@still_clock
def test_a_list_the_sweep_cannot_run_alone_takes_the_whole_re_run():
    """No list, an empty one, one over the cap, and a run of the list that
    measured nothing, a container's kill and a missing tool among them: the
    whole suite again as ever, listing its reds, the reason logged but for a
    project that lists nothing. A project whose re-run lists none has the
    marks and the lines it always had."""
    cap = failed_tests.RERUN_TESTS_CAP
    many = [f"t{n}" for n in range(cap + 1)]
    red = (1, [T_SORT])

    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    class Prints(SelectingLoop):
        says = ""

        def _runs(self, where, argv, cwd, log_file, env):
            rc_ = super()._runs(where, argv, cwd, log_file, env)
            if env and failed_tests.RERUN_TESTS_ENV in env:
                log_file.write(self.says)
            return rc_

    alone = "its failing tests alone "
    for first, listed, says, why in (
            ((1, None), None, "", None),
            ((1, []), None, "", "the full test run went red with an empty "
                                "DEV_FAILED_TESTS list"),
            ((1, many), None, "",
             f"{cap + 1} tests went red, over the cap of {cap}"),
            (red, times_out, "", alone + "came to no result: timed out ("),
            (red, (1, None), "", alone + "left no DEV_FAILED_TESTS list ("),
            (red, (0, None), "", alone + "left no DEV_FAILED_TESTS list ("),
            (red, (1, [T_OLD]), "", alone + "went red on none of them ("),
            (red, (3, None), "", alone + "came to no result: nothing ran ("),
            (red, red, LOST_LINE,
             alone + "came to no result: cut short by a service killed for "
                     "memory or a tool container lost ("),
            (red, red, CEXEC_MISSING,
             alone + "came to no result: unrunnable (tool missing) (")):
        for rc_, mark in ((1, "reproduced"), (0, "flaky: passed on re-run")):
            with tempfile.TemporaryDirectory() as tmp, \
                    patched(Prints, says=says):
                slice_dir, r, sweep, out = swept(
                    tmp, suite_steps(first, alone=[listed] if listed else (),
                                     again=[(rc_, None)]), loop=Prints)
                assert [where for _, where, _ in r.swept_lists] == (
                    ["sweep alone"] if listed else []), why
                assert r.selections[-1][1] == "sweep again"
                assert [list(env) for *_, env in r.swept_envs] == [
                    ["DEV_FAILED_TESTS"],
                    *([["DEV_FAILED_TESTS", "DEV_RERUN_TESTS"]]
                      if listed else []), ["DEV_FAILED_TESTS"]]
                assert r.base_runs == []
                row = sweep_row(sweep, PROJECT)
                log_path = (slice_dir / "sweeps" / "r1"
                            / f"repo_{PROJECT}_test_rerun.log")
                assert row["rerun"] == {
                    "outcome": "red" if rc_ else "green", "duration_s": 0,
                    "log": str(log_path), "reds": None, "artifacts": []}, why
                assert red_facts_of(r, sweep) == ([
                    f"- the full test run: {row['log']}",
                    f"- its re-run ({mark}): {log_path}"], ""), why
                log = (slice_dir / "log.txt").read_text()
                said = f"[full test run] repo/{PROJECT} test: its whole suite runs " \
                       "again: "
                assert (said in log) is (why is not None)
                assert why is None or said + why in log, why
    # a list at the cap runs alone
    with tempfile.TemporaryDirectory() as tmp:
        _, r, sweep, _ = swept(tmp, suite_steps(
            (1, many[:-1]), alone=[(1, many[:1])]))
        assert [s[1] for s in r.selections] == [
            "sweep", "sweep alone", "sweep base"]
        assert len(sweep_row(sweep, PROJECT)["rerun"]["tests"]) == cap


def test_the_whole_re_runs_reds_are_held_against_the_first_runs():
    """Where no list ran alone and both whole runs listed theirs: the mark,
    the measurement and the fixer's dispatch say which were red again and
    which are new, the first tests of a suite broken wholesale by name and the
    rest by their number, and no test is said to pass alone."""
    cap = failed_tests.RERUN_TESTS_CAP
    many = [f"t{n:02}" for n in range(cap + 3)]
    named = ", ".join(f"`{name}`" for name in many[:cap])
    timed_out = [(1, None)]    # the list run alone left none of its own
    for first, alone, reds, mark, runs, went in (
            (many, (), [*many, T_OLD],
             f"{cap + 3} of {cap + 3} tests red again, 1 new",
             f"{named} and 3 more red in both whole runs; `{T_OLD}` red in "
             "the re-run only", f"on {cap + 3} tests"),
            ([], (), [T_OLD], "1 new", f"`{T_OLD}` red in the re-run only",
             "and listed none"),
            ([T_SORT], timed_out, [T_OLD], "0 of 1 tests red again, 1 new",
             f"`{T_SORT}` red in the first only; `{T_OLD}` red in the re-run "
             "only", "on 1 test")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(tmp, suite_steps(
                (1, first), alone=alone, again=[(1, reds)]))
            row = sweep_row(sweep, PROJECT)
            assert (row["rerun"]["first"], row["rerun"]["reds"]) == (first,
                                                                     reds)
            assert "tests" not in row["rerun"] and "list" not in row["rerun"]
            out_dir = slice_dir / "sweeps" / "r1"
            listed, again = (
                out_dir / f"repo_{PROJECT}_test{of}_{PROJECT}_failed-tests.txt"
                for of in ("", "_rerun"))
            said = (f"`{APP_TEST}` went red in the full test run {went}. The whole "
                    f"suite then ran again: RED, {runs}.")
            assert red_facts_of(r, sweep) == ([
                f"- the full test run: {row['log']}",
                *([f"- the tests it listed as red: {listed}"] if first
                  else []),
                f"- its re-run (reproduced, {mark}): {row['rerun']['log']}, "
                f"its reds in {again}"], said)
        with tempfile.TemporaryDirectory() as tmp:
            prompt, _ = told_of_a_sweep_row(tmp, {"rerun": row["rerun"]})
            assert flat(f"- The driver's measurement: {said} "
                        + sweep_prompts.SWEEP_NOT_PLACED.format(tests="them")) \
                in prompt
            assert "Passing alone" not in prompt
            assert "DEV_RERUN_TESTS" not in prompt


def test_a_sweeps_red_the_base_cannot_place_stands_as_the_tree_said():
    """No landing on record, a worktree that cannot be set up, a run there
    that timed out, left no list or went red on none of the tests: no
    placement, and the full run itself never runs the suite whole there."""
    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    left = "left no DEV_FAILED_TESTS list"
    for landed, setup, base, why in (
            (False, 0, None, None),
            (True, 1, None, "came to no result: not run"),
            (True, 0, times_out, "came to no result: timed out"),
            (True, 0, (0, None), left), (True, 0, (1, None), left),
            (True, 0, (1, [T_OLD]), "went red on none of them")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(
                tmp, suite_steps((1, [T_SORT, T_RACE]), alone=[(1, [T_SORT])],
                                 base=[base] if base else ()),
                landed=landed, base_setup_rcs=[setup])
            assert [where for _, where, _ in r.swept_lists] == [
                "sweep alone", *(["sweep base"] if base else [])]
            assert len(r.swept_envs) == 1 + len(r.swept_lists)
            assert bool(r.base_setups) is landed
            rerun = sweep_row(sweep, PROJECT)["rerun"]
            assert rerun["outcome"] == "red" and "base" not in rerun
            assert rerun["tests"] == [{"test": T_SORT, "tree": "red"},
                                      {"test": T_RACE, "tree": "green"}]
            assert run_loop.red_run.placed_by_driver(
                sweep_row(sweep, PROJECT)) is None
            evidence, measured = red_facts_of(r, sweep)
            assert evidence[2].startswith(
                "- its re-run (reproduced, the failing tests alone: 1 of 2 "
                "red again): ")
            assert measured.endswith(
                " which the driver ran again alone on the same tree: "
                f"`{T_SORT}` red again; `{T_RACE}` green alone.")
            log = (slice_dir / "log.txt").read_text()
            said = (f"[full test run] repo/{PROJECT} test: its red not placed: its "
                    "failing tests alone on the commit before the slice ")
            assert (said in log) is (why is not None)
            assert why is None or said + why in log, why
            assert not sweep_base_tree(r).exists()
            assert not r.fake_git.worktrees


class PrintingSweepLoop(Printing, SelectingLoop):
    pass


def test_a_sweeps_red_nothing_placed_is_held_against_its_whole_suite_there():
    """What `red_run.course` asks for: the suite whole on the commit before the
    slice, whose red is the tree's only on the same tests, as a red gate's is:
    by their lists, else by the names their runner prints. A red that no name
    tells from the tree's places nothing, as the suite's counts alone. What it
    came to stands on the row, one that measured nothing too, beside what the
    tests alone did, and in the run's record."""
    def times_out():
        raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)

    in_the_suite = suite_steps((1, [T_SORT]), alone=[(0, [])],
                               again=[(1, [T_SORT])])
    unlisted = suite_steps((1, None), again=[(1, None)])
    older = ": older than the slice by this measurement"
    untold = ("RED, its tests not named: nothing says whether it is this red, "
              "or older than the slice")

    def printed(*lines):
        return kc_said(PROJECT, "FAILED", *lines)

    def failed(n):
        return printed(f"==== {n} failed, 40 passed in 2.00s ====")

    for suites, whole, outcome, placed, said, *prints in (
            (in_the_suite, (1, [T_OLD, T_SORT]), "red", "before_slice",
             f"RED{older}"),
            (in_the_suite, (1, [T_OLD]), "other_red", "in_slice",
             "RED, on other tests: the slice's red"),
            (in_the_suite, (0, []), "green", "in_slice",
             "GREEN: the slice's red"),
            (suite_steps((1, [T_SORT]), alone=[(1, [T_SORT])],
                         base=[(1, None)]), (1, [T_SORT]), "red",
             "before_slice", f"RED{older}"),
            (unlisted, (1, None), "unread", None, untold),
            (unlisted, (1, None), "unread", None, untold, failed(2), failed(1)),
            (unlisted, (1, None), "red", "before_slice", f"RED{older}",
             printed(*pytest_red(T_OLD)), printed(*pytest_red(T_SORT, T_OLD))),
            (unlisted, (1, None), "other_red", "in_slice",
             "RED, on other tests: the slice's red",
             printed(*pytest_red(T_SORT)), printed(*pytest_red(T_OLD))),
            # its suite cannot start in the worktree of that commit
            (unlisted, (1, None), "no_test_ran", None,
             "RED with no test run, no measurement", failed(1),
             printed("ERROR: no such fixture folder")),
            (unlisted, times_out, "timeout", None, "timed out")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, sweep, _ = swept(
                tmp, {**suites, (PROJECT, "whole base"): [whole]},
                loop=PrintingSweepLoop)
            r.prints = {(PROJECT, "whole base"): prints[1:]}
            row = sweep_row(sweep, PROJECT)
            for log in (row["log"], row["rerun"]["log"]) if prints else ():
                Path(log).write_text(prints[0])
            assert run_loop.red_run.placed_by_driver(row) is None
            before, _ = red_facts_of(r, sweep)
            with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
                r._place_red_whole(1, row)
            log = slice_dir / "sweeps" / "r1" / f"repo_{PROJECT}_test_base.log"
            kept = dict(row["rerun"]["whole_base"])
            assert isinstance(kept.pop("duration_s"), int)
            assert kept == {"sha": "base123", "outcome": outcome,
                            "log": str(log)}
            assert run_loop.red_run.placed_by_driver(row) == placed
            evidence, measured = red_facts_of(r, sweep)
            assert evidence[:-1] == before
            assert evidence[-1].startswith(
                "- the whole suite on the commit before the slice, base123: "
                f"{log}")
            assert measured.endswith(
                "The whole suite on base123, the commit before the slice, came "
                f"to: {said}.")
            assert load_state(slice_dir)["gate_sweep"] == sweep
            assert not sweep_base_tree(r).exists()


def test_a_siblings_whole_suite_runs_on_the_siblings_commit_before_the_slice():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"gate_sweep": {"run": 1}, "progress": [], "history": []}
        r._slice_start = {repo: "a0", sib: "s0"}.get
        ran = []

        def base_run(phase_id, target, start, cmds, log_path, tree=None):
            ran.append((target.git_root, target.gate_cwd, start, cmds,
                        log_path))
            return dict.fromkeys(cmds, "green")

        r._base_run = base_run
        row = {"repo": str(sib), "component": PROJECT, "verb": "test",
               "log": str(slice_dir / "a.log"),
               "rerun": {"log": str(slice_dir / "b.log")}}
        r._place_red_whole(1, row)
        assert ran == [(sib, sib, "s0", [APP_TEST],
                        slice_dir / f"Sibling_{PROJECT}_test_base.log")]
        assert row["rerun"]["whole_base"]["sha"] == "s0"


def test_the_sweeps_reds_are_placed_each_by_its_own_two_runs():
    """Each test by its two runs, whichever way the command's exit codes
    went; the row is older than the slice only where every one of its tests
    is, and the slice's where one is."""
    order = [T_OLD, T_SORT, T_RACE]
    with tempfile.TemporaryDirectory() as tmp:
        # red by the list, the command green: a test that passed on a retry
        _, r, sweep, _ = swept(tmp, suite_steps(
            (1, order), alone=[(0, [T_SORT, T_OLD])], base=[(0, [T_OLD])]))
        row = sweep_row(sweep, PROJECT)
        assert row["rerun"]["outcome"] == "red"
        assert [(x["test"], x["tree"], x["base"], x["placed"])
                for x in row["rerun"]["tests"]] == [
            (T_OLD, "red", "red", "older"), (T_SORT, "red", "green", "phase"),
            (T_RACE, "green", "green", "suite_only")]
        assert run_loop.red_run.placed_by_driver(row) == "in_slice"
        evidence, measured = red_facts_of(r, sweep)
        assert ("(reproduced, the failing tests alone: 2 of 3 red again; "
                "1 the slice's, 1 red only in the whole suite, 1 older than "
                "the slice): ") in evidence[2]
        assert measured.endswith(
            f": `{T_SORT}` red on the tree and green on that commit: the "
            "slice's red (a test the slice added has no run there to compare, "
            "and is the slice's by that alone); "
            f"`{T_RACE}` red in neither: red only in the whole suite, which a "
            "pass alone does not make green; "
            f"`{T_OLD}` red on that commit: older than the slice by this "
            "measurement.")
    for alone in ([T_OLD, T_RACE], [T_RACE]):
        with tempfile.TemporaryDirectory() as tmp:
            _, r, sweep, _ = swept(tmp, suite_steps(
                (1, [T_OLD, T_RACE]), alone=[(1, alone)],
                base=[(1, [T_RACE, T_OLD])]))
            row = sweep_row(sweep, PROJECT)
            assert run_loop.red_run.placed_by_driver(row) == "before_slice"
            mark = (f"the failing tests alone: {len(alone)} of 2 red again; 2 "
                    "older than the slice)")
            assert mark in red_facts_of(r, sweep)[0][2]
            # under a ruling the row is no red, and reads as it was measured
            r._ruled_rows = lambda results, commits=None, row=row: [
                ("accepted" if x is row else "green",
                 types.SimpleNamespace(why="w") if x is row else None)
                for x in results]
            r._report_ruling = lambda ruling, where: None
            block = sweep_block_of(r, sweep)
            assert f"{mark}, accepted by ruling (w) — " in block
            assert "GREEN-STANCE" in block


def test_the_sweeps_failing_tests_alone_keep_what_they_left():
    """The copies of the run on the tree, under a name of their own; the run
    on the commit before the slice keeps none."""
    with tempfile.TemporaryDirectory() as tmp:
        front = Path(tmp) / "repo" / "frontend"
        spec = (front / gate_output.TEST_RESULTS_DIR / "a-spec"
                / "error-context.md")

        def writes(text):
            return lambda: (suite_writes(1, {spec: text})(), [T_RACE])

        slice_dir, _, sweep, _ = swept(tmp, suite_steps(
            writes("the suite"), alone=[writes("alone")],
            base=[writes("on the base")],
            component="frontend"), components={"frontend": front})
        row = sweep_row(sweep, "frontend")
        out_dir = slice_dir / "sweeps" / "r1"
        kept = [out_dir / f"repo_frontend_test-results{of}"
                for of in ("", "_rerun_tree")]
        assert (row["artifacts"], row["rerun"]["artifacts"]) == (
            [str(kept[0])], [str(kept[1])])
        assert [(k / "a-spec" / "error-context.md").read_text()
                for k in kept] == ["the suite", "alone"]
        assert not list(out_dir.glob("*rerun_base*results*"))
    # none red alone: the copies are the whole re-run's, under its old name
    with tempfile.TemporaryDirectory() as tmp:
        front = Path(tmp) / "repo" / "frontend"
        spec = (front / gate_output.TEST_RESULTS_DIR / "a-spec"
                / "error-context.md")
        slice_dir, _, sweep, _ = swept(tmp, suite_steps(
            writes("the suite"), again=[writes("the suite again")],
            component="frontend"), components={"frontend": front})
        kept = (slice_dir / "sweeps" / "r1"
                / "repo_frontend_test-results_rerun")
        assert sweep_row(sweep, "frontend")["rerun"]["artifacts"] == [
            str(kept)]
        assert (kept / "a-spec" / "error-context.md").read_text() \
            == "the suite again"


def told_of_a_sweep_row(tmp, row):
    """What the test-fixer on sweep row `row` is told, flat, and the repo."""
    slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
    row = {"repo": str(repo), "component": PROJECT, "verb": "test",
           "outcome": "red", "log": "/s/t.log", **row}
    r = SelectingLoop(slice_dir, [], repo_root=repo)
    r.state = {"phases": {"1": {"status": "merged", "target": PROJECT,
                                **landed_in(repo, "base123", "abc123")}}}
    return flat(r._sweep_fixer_prompt(row, "main", None, [T_SORT], 1,
                                      Path(tmp) / "v.json")), repo


def test_the_sweeps_fixer_is_told_what_the_driver_ran_alone():
    """Where each test's red belongs, or that nothing placed it; how to run a
    list of their own; the runs' logs and lists."""
    base = {"sha": "base123", "log": "/s/t_rerun_base.log", "duration_s": 3}
    placed = [{"test": T_SORT, "tree": "red", "base": "red",
               "placed": "older"}]
    alone = [{"test": T_SORT, "tree": "red"}, {"test": T_RACE, "tree": "green"}]
    for tests, extra, said in (
            (placed, {"base": base},
             "1 test, which the driver ran again alone on the same tree and on "
             f"base123, the commit before the slice: `{T_SORT}` red on that "
             "commit: older than the slice by this measurement. "
             + sweep_prompts.SWEEP_MEASURED),
            (alone, {},
             f"2 tests, which the driver ran again alone on the same tree: "
             f"`{T_SORT}` red again; `{T_RACE}` green alone. "
             + sweep_prompts.SWEEP_NOT_PLACED.format(tests="them"))):
        with tempfile.TemporaryDirectory() as tmp:
            prompt, repo = told_of_a_sweep_row(tmp, {"rerun": {
                "outcome": "red", "log": "/s/t_rerun_tree.log",
                "duration_s": 3, "artifacts": [], "list": "/s/list.txt",
                "tests": tests, **extra}})
            assert (f" - The driver's measurement: `{APP_TEST}` went red "
                    f"in the full test run on {flat(said)} - "
                    "`DEV_RERUN_TESTS=<file> "
                    f"{APP_TEST}`, run from {repo}, runs only the tests "
                    "named in `<file>`, repeated on one process. The "
                    "driver's own list is /s/list.txt. A list of yours is "
                    "written the same way: one name a line, as that file "
                    "has them. ") in prompt
            assert "- the tests it listed as red: /s/list.txt " in prompt
            assert (f"/s/t_rerun_tree.log, its reds in /s/t_rerun_tree_"
                    f"{PROJECT}_failed-tests.txt") in prompt
            assert ("- the same tests on the commit before the slice, "
                    "base123: /s/t_rerun_base.log, its reds in "
                    f"/s/t_rerun_base_{PROJECT}_failed-tests.txt"
                    in prompt) is bool(extra)
            assert f"went red, and {run_loop.SWEEP_AGAIN_LISTED}. " in prompt


def test_the_sweeps_fixer_is_told_what_the_suite_did_after_its_tests_passed():
    """The whole re-run after a list with no red: only a test red in both
    whole runs passes alone and fails in the suite; the others, and all where
    the re-run says nothing of them, nothing placed. The list is the fixer's
    to run either way, and what the re-run itself came to opens it."""
    tests = [{"test": name, "tree": "green", "placed": "suite_only"}
             for name in (T_SORT, T_OLD)]
    none = sweep_prompts.SWEEP_NOT_PLACED.format(tests="them")
    for outcome, reds, said in (
            ("red", [T_SORT, T_OLD],
             f"RED, `{T_SORT}`, `{T_OLD}` red in both whole runs. "
             + sweep_prompts.SWEEP_SUITE_ONLY.format(
                 tests=f"`{T_SORT}`, `{T_OLD}`")),
            ("red", ["new one", T_OLD],
             f"RED, `{T_OLD}` red in both whole runs; `{T_SORT}` red in the "
             "first only; `new one` red in the re-run only. "
             + sweep_prompts.SWEEP_SUITE_ONLY.format(tests=f"`{T_OLD}`") + " "
             + sweep_prompts.SWEEP_NOT_PLACED.format(
                 tests=f"`{T_SORT}`, `new one`")),
            ("red", ["new one"],
             f"RED, `{T_SORT}`, `{T_OLD}` red in the first only; `new one` "
             "red in the re-run only. " + none),
            ("red", None, "RED. " + none),
            ("green", [], "GREEN. " + none),
            ("timeout", None, "timed out. " + none)):
        with tempfile.TemporaryDirectory() as tmp:
            row = {"rerun": {
                "outcome": outcome, "log": "/s/t_rerun.log", "duration_s": 3,
                "reds": reds, "artifacts": [], "list": "/s/list.txt",
                "tests": tests,
                "alone": {"log": "/s/t_rerun_tree.log", "duration_s": 1}}}
            prompt, repo = told_of_a_sweep_row(tmp, row)
            again = (f", its reds in /s/t_rerun_{PROJECT}_failed-tests.txt"
                     if reds else "")
            assert (" - the full test run: /s/t.log - the tests it listed "
                    "as red: /s/list.txt - those tests alone, none red "
                    "again: /s/t_rerun_tree.log - its re-run "
                    f"({red_measurement.rerun_mark(row)}): /s/t_rerun.log{again}"
                    f" - The driver's measurement: `{APP_TEST}` went red "
                    "in the full test run on 2 tests, which the driver ran again "
                    f"alone on the same tree: `{T_SORT}`, `{T_OLD}` green "
                    f"alone. The whole suite then ran again: {said} - "
                    f"`DEV_RERUN_TESTS=<file> {APP_TEST}`, run from {repo}"
                    ", runs only") in prompt, (outcome, reds)
            assert "The driver's own list is /s/list.txt." in prompt
            opens = {"red": run_loop.SWEEP_AGAIN_WHOLE,
                     "green": run_loop.SWEEP_AGAIN_PASSED,
                     "timeout": run_loop.SWEEP_AGAIN_UNREAD.format(
                         mark=red_measurement.rerun_mark(row))}[outcome]
            assert f"went red, and {opens}. " in prompt


def test_a_whole_re_runs_row_reads_as_it_did_before_the_lists():
    """A row a run on 0.10.164 recorded, and one whose suite lists nothing: in
    the marks, the fixer's prompt and what the red's record says a re-run is
    the suite's."""
    row = {"rerun": {"outcome": "red", "log": "/s/t_rerun.log",
                     "duration_s": 3, "artifacts": ["/s/kept"]}}
    assert red_measurement.rerun_mark(row) == "reproduced"
    assert red_measurement.rerun_mark(row, short=True) == "reproduced"
    assert run_loop.red_run.placed_by_driver(row) is None
    evidence = ["- the full test run: /s/t.log",
                "- its re-run (reproduced): /s/t_rerun.log",
                "- copied: /s/kept"]
    with tempfile.TemporaryDirectory() as tmp:
        prompt, repo = told_of_a_sweep_row(tmp, row)
        assert (f"went red, and {run_loop.SWEEP_AGAIN_WHOLE}. What the runs "
                "left, copied before anything else ran: "
                f"{' '.join(evidence)} - The tests that run listed as red: "
                f"`{T_SORT}`.") in prompt
        assert "The driver's measurement" not in prompt
        assert "DEV_RERUN_TESTS" not in prompt
        r = SweepRunLoop(slice_dir := Path(tmp) / "specs" / "slices"
                         / "074_test_slice", [], repo_root=repo)
        assert slice_dir.is_dir()
        assert r._red_facts({"repo": str(repo), "component": PROJECT,
                             "verb": "test", "outcome": "red",
                             "log": "/s/t.log", **row}) == (evidence, "")


def test_a_resume_takes_a_whole_re_run_an_older_plugin_recorded():
    """0.10.164 swept and was stopped before the fixer: its row has a re-run
    of the whole suite, and the fixer takes it as that."""
    with tempfile.TemporaryDirectory() as tmp:
        def killed(*args):
            raise KeyboardInterrupt

        slice_dir, repo = make_slice(tmp, config=SELECTING_RC)
        with tree_is(TREE), contextlib.redirect_stderr(io.StringIO()):
            r = SelectingLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                              suites=suite_steps((1, [T_SORT]),
                                                 alone=[(1, None)],
                                                 again=[(1, None)]))
            r._sweep_reds = killed
            assert run_to_exit(r) == 130
            state = load_state(slice_dir)
            rerun = sweep_row(state["gate_sweep"], PROJECT)["rerun"]
            assert rerun.pop("reds") is None
            assert set(rerun) == {"outcome", "log", "duration_s", "artifacts"}
            (slice_dir / "state.json").write_text(json.dumps(state))
            r = SelectingLoop(slice_dir, [sweep_fix(), V["review_signoff"],
                                          *TAIL], repo_root=repo, resume=True)
            assert run_to_exit(r) == 0 and not r.script
        prompt = flat(fixer_prompt(r))
        assert "when the driver ran it once more on the same tree" in prompt
        assert "its re-run (reproduced): " in prompt
        assert "The driver's measurement" not in prompt


def test_the_gates_fixer_is_told_how_to_run_a_list_where_the_driver_ran_one():
    """By the run on the phase's tree, whatever the merge base's came to: a
    base from before the project read the variable proves nothing against it.
    Nothing where that run measured nothing, or no list was run."""
    lint = f"kc project lint --project {PROJECT}"
    red = (1, [T_SORT])
    # a full measurement gates the tree again, red, before the fixer
    for gates, tree, base, worked in (
            ([red], [red], (), True), ([red], (), (), True),
            ([red, red], [red], [(1, None)], True),
            ([red, red], [(1, None)], (), False),
            ([(1, None), red], (), (), False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, code = listing_run(
                tmp, FIXED, suites=one_suite(gates, tree=tree, base=base))
            assert code == 0 and not r.script
            m, prompt = measurement(slice_dir), flat(fixer_prompt(r))
            path = str(outputs_of(r) / f"gate_r1_{PROJECT}_failed-tests.txt")
            assert m.get("lists") == ({APP_TEST: path} if worked else None)
            assert ("DEV_RERUN_TESTS" in prompt) is worked
            assert (f" - `DEV_RERUN_TESTS=<file> {APP_TEST}`, run from "
                    f"{r.repo_root}, runs only the tests named in `<file>`, "
                    "repeated on one process. The driver's own list is "
                    f"{path}. A list of yours is written the same way: one "
                    "name a line, as that file has them. - The phase's "
                    "section of the plan:" in prompt) is worked
    # the lint's own fixer: no command that takes a list went red
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(tmp, FIXED, lint_rcs=[1, 1, 0])
        assert code == 0 and measurement(slice_dir)["red"] == [lint]
        assert "DEV_RERUN_TESTS" not in fixer_prompt(r)
    # two suites: each command with the list that is its own
    assert flat(red_measurement.rerun_list_line({"a b": "/1", "c": "/2"}, "/w")) == (
        "- `DEV_RERUN_TESTS=<file> a b` and `DEV_RERUN_TESTS=<file> c`, run "
        "from /w, each run only the tests named in `<file>`, repeated on one "
        "process. The driver's own list is /1 for `a b`; /2 for `c`. A list "
        "of yours is written the same way: one name a line, as that file has "
        "them.")
    assert red_measurement.rerun_list_line({}, "/w") == ""


# -- the close-out report -----------------------------------------------------
#
# Every out-of-scope observation goes in <slice>/close-out.md; the driver
# creates it (idempotently), points every dispatch at it and at close_out.py
# (the only way to write to it), appends its own deterministic entries,
# records what the header needs (bail-outs, appended phases), renders it
# before the doc phase and at completion, and stamps the header when the
# run completes.

CLOSE_OUT_TOOL = str(Path(__file__).resolve().parent / "close_out.py")

def test_run_start_creates_and_commits_the_report_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        record = (slice_dir / "close-out-record.md").read_text()
        assert record.startswith("# Close-out record — slice 074 — test slice\n")
        specs = r.fake_git.specs_ops()
        creates = [c for c in specs if c[2] == "commit"
                   and c[4] == "slice 074: close-out report"]
        assert len(creates) == 1
        # A run started with the plan loop's report in place leaves it be.
        (slice_dir / "state.json").unlink()
        run_loop.append_entry(slice_dir, "event", "planning saw something",
                              "body", consequence="none")
        plan = (slice_dir / "plan.md").read_text()
        (slice_dir / "plan.md").write_text(re.sub(r" ✅ DONE \S+", "", plan))
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], repo_root=repo)
        assert run_to_exit(r2) == 0
        assert "### E1 — planning saw something" in load_report(slice_dir)
        assert not [c for c in r2.fake_git.specs_ops()
                    if c[2] == "commit" and c[4] == "slice 074: close-out report"]


def test_resume_creates_the_report_when_the_run_predates_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        assert (slice_dir / "close-out.json").exists()
        assert any(c[2] == "commit" and "close-out report" in c[4]
                   for c in r.fake_git.specs_ops())


def test_every_dispatch_carries_the_report_path():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        script = [
            V["exec_done"], FIXER_ISSUES,             # executor, the fixer,
            V["exec_done"],                           # gate-fix
            V["review_issues"], V["exec_done"],       # round 1 + review-fix
            V["review_signoff"],
            *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        pointer = f"close-out report is {slice_dir / 'close-out.md'}"
        by_role = {}
        for role, prompt in r.prompts:
            by_role.setdefault(role, []).append(prompt)
        # the gate's test-fixer hands back to the driver, never to the report
        assert not any(pointer in p for p in by_role.pop("test-fixer"))
        # initial executor, gate-fix round, review-fix round
        assert len(by_role["code-writer"]) == 3
        assert all(pointer in p for p in by_role["code-writer"])
        # round 1 full review and the round 2 delta review
        assert len(by_role["code-reviewer"]) == 2
        assert all(pointer in p for p in by_role["code-reviewer"])
        assert all(pointer in p for p in by_role["test-agent"])
        assert all(pointer in p for p in by_role["doc-writer"])
        # …and the tool, in the one dispatch line — the installed
        # close_out.py by absolute path, in the invocation and in the
        # pointer to its labels, the ban on hand edits, and `append`'s
        # arguments — never restated within a prompt.
        report = slice_dir / "close-out.md"
        for _, prompt in [(role, p) for role, p in r.prompts
                          if role != "test-fixer"]:
            assert prompt.count(CLOSE_OUT_TOOL) == 2, prompt
            assert f"`python3 {CLOSE_OUT_TOOL}\n<verb> {report} …`" in prompt
            assert f"`python3 {CLOSE_OUT_TOOL} labels` prints" in prompt
            assert "never edit either file by hand" in prompt
            assert prompt.count("close_out.py append <close-out.md> --kind") == 1
        # and no prompt still speaks of cards — but for the ruling words
        # `append`'s --proposal names
        append = close_out.verb_usage("append")
        assert not any("card" in p.replace(append, "") for _, p in r.prompts)


def test_report_is_rendered_before_the_doc_phase_and_at_completion():
    """A run that stalls in the doc phase leaves a report that can be read,
    so the driver renders before dispatching the doc-writer: the asks by
    route, graded entries first, struck entries' headings in the record's
    Record. The wrap-up the unlabelled entries wait for has rendered once
    before that, when it was over, and completion renders again (idempotent)
    and then stamps."""
    plant = {}

    def plant_entries(loop):
        # The review's session leaves entries in arrival order, one of
        # them struck — no write renders.
        d = loop.slice_dir
        run_loop.append_entry(d, "Bugs", "a nit", "b1", consequence="c1",
                              provenance="read P1 r1", severity="nit")
        run_loop.append_entry(d, "Bugs", "the major one", "b2",
                              consequence="c2", provenance="witnessed P2",
                              severity="major")
        run_loop.append_entry(d, "Bugs", "a minor", "b3", consequence="c3",
                              provenance="read P1 r1", severity="minor")
        close_out_edits.strike_entry(d, "B1", "dup of B3")
        plant["planted"] = load_report(d)

    def snapshot(loop):
        plant["at_doc_dispatch"] = (
            loop.slice_dir / "close-out-record.md").read_text()

    script = [
        V["exec_done"], (*V["review_signoff"], plant_entries),
        (*V["doc_done"], snapshot), V["test_clean"],
    ]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert plant["planted"] == "", "no write renders"
        seen = plant["at_doc_dispatch"]
        # Rendered when the doc-writer was dispatched: the unlabelled
        # defects asked, major before minor; the struck nit's heading in the
        # Record, its body in the store.
        body = seen[seen.index("\n## "):]
        assert (body.index("## Asked")
                < body.index("### B2 — the major one · major")
                < body.index("### B3 — a minor · minor")
                < body.index("## Record")
                < body.index("### ~~B1 — a nit · nit~~ — dup of B3"))
        assert "b1\n" not in body
        doc = (slice_dir / "close-out.md").read_text()
        assert doc.index("## the major one") < doc.index("## a minor")
        # Completion rendered again and stamped: byte-identical sections,
        # header stamped, counts unchanged.
        final = (slice_dir / "close-out-record.md").read_text()
        assert final[final.index("\n## "):] == body
        assert "<not yet stamped>" not in final
        log = (slice_dir / "log.txt").read_text()
        assert ("close-out report: to you 0 · card requests 0 · wrap-up 0 · "
                "unlabelled 2 · closed 0 · record 0 — A 0 · D 0 · E 0 · B 2 · "
                "P 0 · T 0 · I 0") in log
        assert log.count("close-out rendered: ") == 3
        assert ("close-out rendered: close-out-record.md and close-out.md written: "
                "2 asks") in log
        assert len(r.wrap_up_sessions) == 1


def test_bail_outs_and_appended_phases_are_recorded_for_the_header():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"})],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        state = load_state(slice_dir)
        assert [b["reason"] for b in state["bailouts"]] == ["blocked"]
        assert state["bailouts"][0]["phase"] == "1"
        assert state["bailouts"][0]["question"] is False
        # The count survives the resume that unlinks bailout.json, and an
        # acceptance round's appended phase is recorded as appended, not
        # planned.
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            V["exec_done"], V["review_signoff"],
            *TAIL,
        ]
        r2 = ScriptedLoop(slice_dir, script, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        state = load_state(slice_dir)
        assert len(state["bailouts"]) == 1
        assert state["known_phases"] == ["1", "2"]
        assert state["appended_phases"] == ["2"]
        # The header is stamped from that state when the run completes.
        report = load_report(slice_dir)
        assert "<not yet stamped>" not in report
        header = report[report.index("Run:"):report.index("\n## ")]
        header = " ".join(header.split())
        assert "2 phases (1 planned, P2 appended)" in header
        assert "1 bail-out" in header
        assert "2 acceptance rounds" in header
        assert "doc phase done" in header
        assert "$" not in header      # the header carries no cost
        log = (slice_dir / "log.txt").read_text()
        # the one event is that bail, written by the resume, in the record
        assert ("close-out report: to you 0 · card requests 0 · wrap-up 0 · "
                "unlabelled 0 · closed 0 · record 1 — A 0 · D 0 · E 1 · B 0") in log


def test_a_bail_renders_the_report_and_commits_nothing():
    """A run that stops leaves its report rendered from the store as it
    stood — the header naming the stage it stopped in — and the files as
    they are: a bail adds no commit."""
    def appends(loop):
        run_loop.append_entry(loop.slice_dir, "defect", "found on the way", "b",
                              consequence="c")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"},
                                      appends)],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        report = load_report(slice_dir)
        assert "### B1 — found on the way" in report
        assert "run bailed in its phases" in " ".join(report.split())
        assert ("close-out rendered: close-out-record.md and close-out.md written: 1 ask"
                in (slice_dir / "log.txt").read_text())
        commits = [c for c in r.fake_git.specs_ops() if c[2] == "commit"]
        assert [c[4] for c in commits] == ["slice 074: close-out report"]

    # A render that fails is logged; the bail keeps its code.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def breaks_the_store(loop):
            (loop.slice_dir / "close-out.json").write_text("{ torn")

        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "question",
                                                       "summary": "which?"},
                                      breaks_the_store)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        assert "close-out not rendered: " in (slice_dir / "log.txt").read_text()


def test_every_stop_becomes_one_notable_event_written_by_the_resume():
    """The report's Events said the run recorded no bail-out beneath a
    header counting one. Each stop is written once its resume has the report
    and the spec tree back — once, however many resumes follow."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "blocked", "summary": "no creds for the registry"})],
            repo_root=repo)
        assert run_to_exit(r1) == 3
        row, = load_state(slice_dir)["bailouts"]
        assert row["details"] == "no creds for the registry"
        assert row["run_phase"] == "phases" and "reported" not in row
        assert "### E" not in entries_in_full(slice_dir), "not while stopped"

        r2 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "question", "summary": "which registry, prod or dev?"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 4
        events = entries_in_full(slice_dir)
        assert "### E1 — Run stopped (blocked) in P1\n" in events
        assert "> no creds for the registry" in events
        assert "resumed" in events
        assert ("**Provenance:** witnessed — the driver's bail record in "
                "state.json") in events
        assert "**Consequence:** none the loop acts on" in events
        assert "### E2" not in events, "the question is still open"
        first, second = load_state(slice_dir)["bailouts"]
        assert first["reported"] is True and "reported" not in second

        r3 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r3) == 0
        events = entries_in_full(slice_dir)
        assert events.count("Run stopped (blocked) in P1") == 1
        assert "### E2 — Run paused for an operator question in P1\n" \
            in events
        assert "> which registry, prod or dev?" in events
        assert "### E3" not in events
        assert all(b["reported"] for b in load_state(slice_dir)["bailouts"])


def test_a_run_action_stop_is_a_notable_event_in_its_own_words():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "action", "summary": "Run the plan Job at abc123.",
            "paste_back": "its last line"})], repo_root=repo)
        assert run_to_exit(r1) == 4
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        events = entries_in_full(slice_dir)
        assert "### E1 — Run paused for an action outside the run in P1\n" \
            in events
        assert ("The action, as the driver recorded it:\n\n"
                "> Run the plan Job at abc123.") in events
        assert ("**Consequence:** none the loop acts on — the action was "
                "done and what was pasted back was in before the run resumed "
                "where it paused") in events.replace("\n", " ")
        assert "operator question" not in events
        assert "The question, as" not in events


def test_a_resume_that_dispatches_nothing_reports_the_stop_at_completion():
    """An acceptance round whose verdict was written as the run died, with
    nothing left to run behind it: the resume takes the verdict and completes
    without a session. It enters the stop as it takes it, and where that entry
    could not be written, once more when the run is over."""
    refused = iter([close_out_store.ReportError("the store is locked")])

    def busy(*args, **kw):
        for error in refused:
            raise error
        return close_out_store.append_entry(*args, **kw)
    with tempfile.TemporaryDirectory() as tmp, patched(
            run_loop, append_entry=busy):
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)],
            config=rc(doc=False))
        state = merged_state(repo, "acceptance", **green_sweep(repo))
        state["bailouts"] = [
            {"reason": "blocked", "phase": None, "question": False,
             "ts": "2026-09-21T08:00:00.000000+02:00", "run_phase": "delivery",
             "details": "the cluster was down"}]
        verdict_path = slice_dir / "test_phase_result_r1.json"
        verdict_path.write_text(json.dumps(V["test_clean"][1]))
        state.update(test_rounds=1, in_flight={
            "role": "test-agent", "phase": None, "round": 1,
            "verdict_path": str(verdict_path)})
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.spawned and not r.wrap_up_sessions
        assert ("### E1 — Run stopped (blocked) in the delivery"
                in entries_in_full(slice_dir))
        assert load_state(slice_dir)["bailouts"][0]["reported"] is True


def test_a_stop_outside_a_phase_and_a_row_without_details_are_reported():
    """No phase named: the stage the run stopped in heads the entry. A row an
    earlier driver wrote has no details, and says where they are."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance")
        state["bailouts"] = [
            {"reason": "unpushed", "phase": None, "question": False,
             "ts": "2026-09-20T10:11:12.000000+02:00"},
            {"reason": "blocked", "phase": None, "question": False,
             "ts": "2026-09-21T08:00:00.000000+02:00",
             "run_phase": "acceptance",
             "details": "the cluster was down\n\n### not a heading"}]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 0
        events = entries_in_full(slice_dir)
        assert "### E1 — Run stopped (unpushed) outside any phase" in events
        assert "the stop is in full in log.txt" in events
        assert "Stopped 2026-09-20 10:11; resumed" in events
        assert "### E2 — Run stopped (blocked) at acceptance" in events
        # quoted, so an agent's text can never open an entry of its own
        assert "> ### not a heading" in events and "### E3" not in events


def test_a_fix_phases_writer_question_resumes_into_its_writer_round():
    """A fix phase's writer `question` stops the run like any phase's, and
    the resume dispatches its writer again, under the review-fix contract,
    never a review of the unchanged branch (operator ruling, post-125)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps"},
                   write_review_file("# Review r1\n\nfindings\n")),
                  ("code-writer", {"outcome": "question",
                                   "summary": "which mount point?"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"]) == ("operator_question", "2")
        assert "which mount point?" in bail["details"]

        # Job 3 wrote the ruling into the plan and resumed: the first
        # dispatch is P2's writer, its input the review report.
        script2 = [("code-writer", {"outcome": "done",
                                    "summary": "ruling applied"}),
                   V["review_signoff"], *TAIL]
        r2 = ScriptedLoop(slice_dir, script2, resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P2")
        assert run_to_exit(r2) == 0 and not r2.script
        assert r2.spawned[0][:2] == ("code-writer", "2")
        assert "code_review_r1.md" in r2.prompts[0][1]
        assert load_state(slice_dir)["phases"]["2"]["status"] == "merged"


def test_executor_blocked_bails_as_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked",
                                   "summary": "harness broken"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["question"] is False


def test_review_round2_gets_delta_prompt():
    """Round 2 of a cycle reads the fix phases' landed ranges alone: its
    diff file holds the fix phase's section, not the reviewed phase's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = " a.py | 2 +-\n 1 file changed"
        assert run_to_exit(r) == 0
        reviews = reviews_of(r)
        assert reviews[0].startswith("Review what slice")
        assert reviews[1].startswith("Re-review slice 074_test_slice")
        first = (slice_dir / "review" / "diff_r1" / "repo.diff").read_text()
        second = (slice_dir / "review" / "diff_r2" / "repo.diff").read_text()
        assert f"{repo} — P1: git diff" in first and "— P2:" not in first
        assert f"{repo} — P2: git diff" in second and "— P1:" not in second


def test_dead_review_round_advances_nothing():
    """A reviewer that reports blocked bails without banking the review —
    the review record stays where it was."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "blocked",
                                     "summary": "cannot review"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["cycle"], rv["round"], rv["reviewed"]) \
            == (0, 0, 0, [])


# -- a shared repo as a Target: the phase's worktree --------------------------
#
# A repo kc marks shared is one clone every environment of the project
# mounts, and whatever branch it stands on is every session's. The spec repo
# is one — and holds the driver's own run record besides. A phase on it works
# in a linked worktree of its own under the scratch root; the shared checkout
# never leaves its base, and the phase merges into it there.

def where_clause(work, root, base="main"):
    return (f" in the worktree {work} — a linked checkout of {root}; "
            f"{root}'s own tree stays on {base}, and the plan is edited "
            f"there, never under {work}/slices")


def test_a_shared_repos_phase_is_dispatched_gated_and_checked_in_its_worktree():
    """Every working-tree read and write of the phase goes to the worktree —
    the executor's pointer, the gate, the dirty checks — and the shared
    checkout is never checked out. No dispatch carries the old run-record
    fence: the record is untracked, so never in a worktree."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        gated_specs(tmp)
        specs = specs_phase(slice_dir, tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        work = specs_worktree(r)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0
        where = where_clause(work, specs)
        for role in ("code-writer", "code-reviewer"):
            for prompt in [p for got, p in r.prompts if got == role]:
                assert "git add -A" not in prompt
        assert where in next(p for role, p in r.prompts
                             if role == "code-writer")
        writer = flat(next(p for role, p in r.prompts
                           if role == "code-writer"))
        assert (f"after you hand back: {spec_check_hint(work)}, then `kc "
                f"project test` and `kc project lint` from {work}.") in writer
        assert r.gate_cwds and set(r.gate_cwds) == {work}
        adds = [c for root, c in r.fake_git.calls
                if c[:2] == ("worktree", "add")]
        assert adds == [("worktree", "add", "--lock", "--reason",
                         r.fake_git.lock_reasons[0], str(work), "-b",
                         "phase/074-P1", "main")]
        assert r.fake_git.lock_reasons[0].startswith("slice 074 P1: ")
        assert f"pid {os.getpid()}" in r.fake_git.lock_reasons[0]
        dirty_checks = [root for root, c in r.fake_git.calls
                        if c[:2] == ("status", "--porcelain")
                        and str(root) == str(work)]
        assert dirty_checks, "the phase never dirty-checked its worktree"
        assert not [c for root, c in r.fake_git.calls
                    if str(root) == str(specs) and c[0] == "checkout"]
        merges = [c for root, c in r.fake_git.calls
                  if str(root) == str(specs) and c[0] == "merge"]
        assert merges == [("merge", "-m", "slice 074: merge phase/074-P1 (P1)",
                           "phase/074-P1")]
        assert not work.exists() and not r.fake_git.worktrees
        state = load_state(slice_dir)
        assert "worktree" not in state["phases"]["1"]
        assert state["phases"]["1"]["landed"]["root"] == str(specs)
        assert state["shared_repos"] == [str(specs)]


def test_the_spec_repo_works_in_a_worktree_shared_or_not():
    """The tree holding the slice folder is never branched under the run,
    which writes its record there and asserts it on its base before every
    dispatch — kc's flag or no."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["shared_repos"] == []
        assert r.fake_git.lock_reasons
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert where_clause(specs_worktree(r), specs) in writer


def test_an_unshared_targets_merge_is_the_fast_forward_it_always_was():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert not [c for _, c in r.fake_git.calls if c[0] == "worktree"]
        at_repo = [c for root, c in r.fake_git.calls
                   if str(root) == str(repo)
                   and c[0] in ("checkout", "merge", "branch")
                   and c[:2] != ("branch", "--list")]
        merge = at_repo.index(("merge", "--ff-only", "phase/074-P1"))
        assert at_repo[merge - 1:merge + 2] == [
            ("checkout", "main"), ("merge", "--ff-only", "phase/074-P1"),
            ("branch", "-D", "phase/074-P1")]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert " in the worktree " not in writer


def test_a_worktree_left_dirty_at_the_merge_bails():
    def leaves_work_behind(loop):
        loop.fake_git.dirty_roots[str(specs_worktree(loop))] = " M api.md\n"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        gate = r._run_gate

        def gate_leaves_work_behind(*args, **kw):
            result = gate(*args, **kw)
            leaves_work_behind(r)
            return result

        r._run_gate = gate_leaves_work_behind
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "worktree dirty at merge" in bail["details"]
        assert str(specs_worktree(r)) in bail["details"]
        # the bail leaves the worktree for the resume, and the shared
        # checkout was never off its base to restore
        assert specs_worktree(r).exists()
        assert "worktree" in load_state(slice_dir)["phases"]["1"]


def test_a_resume_resets_a_shared_repos_phase_in_its_worktree():
    """The dead round's uncommitted work goes with a plain `reset --hard` —
    in the worktree, where nothing but the phase writes. A code repo's
    resume resets its own tree, as ever."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs_phase(slice_dir, tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state("../specs", stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        work = specs_worktree(r)
        work.mkdir(parents=True)
        (work / ".git").write_text("gitdir: a fake's\n")
        r.fake_git.branch_at[str(work)] = "phase/074-P1"
        assert run_to_exit(r) == 0
        assert [(str(root), c) for root, c in r.fake_git.mutations("reset")] \
            == [(str(work), ("reset", "--hard", "HEAD"))]
        assert not r.fake_git.mutations("restore")
        assert not [c for _, c in r.fake_git.calls
                    if c[:2] == ("worktree", "add")], "reused, not re-added"
        assert f"resuming at stage executor in {work}" \
            in (slice_dir / "log.txt").read_text()

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        assert [c for _, c in r.fake_git.mutations("reset")] \
            == [("reset", "--hard", "HEAD")]
        assert not r.fake_git.mutations("restore")


# -- a shared repo's phase over real git ---------------------------------------
#
# The worktree and the merge are git's own behaviour — a locked registration,
# a refused fast-forward, a conflict — so these run it for real: sessions,
# gates and kc stay scripted, every git call is git's.

class SpawningRealLoop(SpawningLoop, RealGitLoop):
    """RealGitLoop with the real `_spawn`, its sessions faked."""


def run_real(r):
    """`r`'s run or resume with its sessions faked: its exit code."""
    with patched(kc_session, run_kc_session=r.run_kc_session), \
            contextlib.redirect_stderr(io.StringIO()):
        return run_to_exit(r)


def base_commit(n, text):
    """Another session's commit of api.md's line `n` on the shared base."""
    def step(loop):
        edit_line(loop.spec_root / "api.md", n, text)
        sh(loop.spec_root, "commit", "-qm", "another session's", "--",
           "api.md")
    return step


def base_edit(n, text):
    """Another writer's edit of api.md's line `n`, left uncommitted in the
    shared checkout."""
    def step(loop):
        edit_line(loop.spec_root / "api.md", n, text)
    return step


def subjects(specs):
    return sh(specs, "log", "--format=%s", "main").splitlines()


def test_a_shared_repos_phase_fast_forwards_its_base_and_leaves_nothing():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        seen = {}

        def looks(loop):
            seen["branch"] = sh(specs, "rev-parse", "--abbrev-ref", "HEAD")
            seen["listed"] = sh(specs, "worktree", "list", "--porcelain")

        r, code = shared_run(slice_dir, repo, specs, looks)
        assert code == 0
        work = r.worktree_root / "specs" / "074-P1"
        # while the phase worked, the shared checkout stayed on main and
        # the worktree was registered locked, on the phase's branch
        assert seen["branch"] == "main"
        assert f"worktree {work}\n" in seen["listed"]
        assert "branch refs/heads/phase/074-P1" in seen["listed"]
        assert "locked slice 074 P1: " in seen["listed"]
        assert r.gate_cwds == [work]
        # a fast-forward: no merge commit, the phase's commit on main
        assert not sh(specs, "log", "--merges", "--format=%H", "main")
        assert subjects(specs)[:2] == ["slice 074: stamp P1 done",
                                       "P1: the contract"]
        assert (specs / "api.md").read_text().startswith(
            "line 1, the phase's\n")
        assert "merged into main in specs (fast-forward)" \
            in (slice_dir / "log.txt").read_text()
        # nothing left behind: the worktree, its registration, the branch
        assert not work.exists()
        assert sh(specs, "worktree", "list", "--porcelain").count(
            "worktree ") == 1
        assert not sh(specs, "branch", "--list", "phase/074-P1")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and "worktree" not in ps
        assert ps["landed"]["head"] == sh(specs, "rev-parse", "main~1")


def test_a_base_that_moved_under_the_phase_gets_a_merge_commit():
    """The shared base moves with every session's commit; the branch is
    merged, never rebased — the phase's commits keep their shas."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_commit(10, "line 10, another session's"))
        assert code == 0
        merges = sh(specs, "log", "--merges", "--format=%s", "main")
        assert merges == "slice 074: merge phase/074-P1 (P1)"
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text
        assert "line 10, another session's" in text
        ps = load_state(slice_dir)["phases"]["1"]
        assert sh(specs, "merge-base", "--is-ancestor", ps["landed"]["head"],
                  "main") == ""
        assert "merged into main in specs (a merge commit — main had moved)" \
            in (slice_dir / "log.txt").read_text()


def test_a_shared_repos_landed_base_is_where_the_branch_forked():
    """The landed range starts where the branch forked from the base, taken
    before the merge (AIWF-104) — after it, the merge base is the branch's
    own head — whether the merge fast-forwards or makes a merge commit."""
    if shutil.which("git") is None:
        return
    for also in ((), (base_commit(10, "line 10, another session's"),)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, specs = real_shared_slice(tmp)
            r, code = shared_run(slice_dir, repo, specs, *also)
            assert code == 0
            landed = load_state(slice_dir)["phases"]["1"]["landed"]
            # the phase's one commit, from the commit it was made on
            assert landed["base"] \
                == sh(specs, "rev-parse", f"{landed['head']}^")
            assert sh(specs, "log", "--format=%s",
                      f"{landed['base']}..{landed['head']}") \
                == "P1: the contract"


def test_another_writers_edit_in_the_merges_way_is_swept_and_the_merge_goes_on():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_edit(10, "line 10, left uncommitted"))
        assert code == 0
        assert "slice 074: edits left uncommitted in specs, swept at P1's " \
               "merge" in subjects(specs)
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text
        assert "line 10, left uncommitted" in text
        assert not sh(specs, "status", "--porcelain", "--", "api.md")
        assert "swept into main: api.md" in (slice_dir / "log.txt").read_text()


def test_a_conflict_bails_for_a_hand_merge_and_the_resume_stamps_it():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_commit(1, "line 1, another session's"))
        assert code == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "Merge phase/074-P1 into main in" in bail["details"]
        assert "CONFLICT (content): Merge conflict in api.md" in bail["details"]
        # aborted: the shared checkout as it stood, the worktree kept
        assert not (specs / ".git" / "MERGE_HEAD").exists()
        assert not sh(specs, "status", "--porcelain", "--", "api.md")
        work = r.worktree_root / "specs" / "074-P1"
        assert work.exists()
        assert load_state(slice_dir)["phases"]["1"]["stage"] == "merging"

        # the operator merges by hand
        subprocess.run(["git", "merge", "-q", "phase/074-P1"], cwd=specs,
                       capture_output=True)
        (specs / "api.md").write_text(
            "line 1, as the operator settled it\n"
            + "".join(f"line {n}\n" for n in range(2, 11)))
        sh(specs, "add", "api.md")
        sh(specs, "commit", "-qm", "merge P1 by hand")

        r2 = RealGitLoop(slice_dir, [V["review_signoff"], V["test_clean"]],
                         resume=True, repo_root=repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r2) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and "worktree" not in ps
        assert not work.exists()
        assert not sh(specs, "branch", "--list", "phase/074-P1")
        said = subjects(specs)
        assert said.count("slice 074: stamp P1 done") == 1
        assert (said.index("slice 074: stamp P1 done")
                < said.index("merge P1 by hand"))
        assert "already merged into main" in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["bailouts"][0]["reported"] is True


def test_the_slice_tree_is_taken_back_out_of_the_branch_and_logged():
    """A writer that greps for plan.md finds the worktree's copy too. What
    the branch changed under slices/ goes back to the fork in one commit,
    and the gate runs again on the head that moved."""
    def misplaces(loop):
        work = Path(loop.state["phases"]["1"]["worktree"])
        plan = work / "slices" / "074_test_slice" / "plan.md"
        plan.write_text(plan.read_text() + "\n**Done (P1).** misplaced\n")
        stray = work / "slices" / "075_other" / "notes.md"
        stray.parent.mkdir(parents=True)
        stray.write_text("not this phase's\n")
        sh(work, "add", "-A")
        sh(work, "commit", "-qm", "P1: the done-record, in the wrong copy")

    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs, misplaces)
        assert code == 0
        assert ("slice 074: slices/** taken back out of phase/074-P1 — the "
                "slice tree is never a phase's deliverable") in subjects(specs)
        shipped = sh(specs, "show", "main:slices/074_test_slice/plan.md")
        assert "misplaced" not in shipped
        assert not sh(specs, "ls-tree", "-r", "--name-only", "main", "--",
                      "slices/075_other")
        assert "line 1, the phase's" in (specs / "api.md").read_text()
        log = (slice_dir / "log.txt").read_text()
        assert "changed the slice tree — taken back out" in log
        assert "slices/074_test_slice/plan.md" in log
        assert "slices/075_other/notes.md" in log
        assert len(r.gate_cwds) == 2, "the moved head is gated again"


def test_a_resume_reuses_the_worktree_or_adds_it_again_over_a_stale_registration():
    """The registration lives in the shared git dir, locked: another
    environment sees it pointing at nothing, and so does this one after a
    Reset wipes the scratch root. Either way the resume unlocks and prunes
    what holds the branch and adds the worktree again from the branch —
    the committed work is all there."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        branch = "phase/074-P1"
        ps = {"status": "pending", "stage": None, "executor_rounds": 1}

        def ensure(existing=branch):
            with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
                return r._ensure_worktree("1", ps, specs, "main", branch,
                                          existing)

        work = ensure(existing="")
        assert work == r.worktree_root / "specs" / "074-P1"
        assert ps["worktree"] == str(work)
        listed = sh(specs, "worktree", "list", "--porcelain")
        assert f"branch refs/heads/{branch}" in listed
        assert "locked slice 074 P1: " in listed
        edit_line(work / "api.md", 1, "committed")
        sh(work, "commit", "-qam", "the phase's work")
        edit_line(work / "api.md", 2, "left uncommitted")
        (work / "notes").mkdir()
        (work / "notes" / "new.md").write_text("an untracked draft\n")
        ps.update(status="in_progress", stage="review")

        # reused, reset to its last commit...
        assert ensure() == work
        text = (work / "api.md").read_text()
        assert "committed" in text and "left uncommitted" not in text
        # ...once what the reset dropped is set aside: a patch git applies
        # back, the untracked file copied and still in the tree, and nothing
        # of it showing in the spec repo's own status
        out = set_aside_dir(slice_dir)
        assert [rec["patch"] for rec in ps.pop("set_aside")] \
            == [str(out / "r1.patch")]
        assert (out / "r1-untracked" / "notes" / "new.md").read_text() \
            == "an untracked draft\n"
        assert (work / "notes" / "new.md").exists()
        assert "set-aside" not in sh(specs, "status", "--porcelain",
                                     "--untracked-files=all")
        sh(work, "apply", str(out / "r1.patch"))
        assert (work / "api.md").read_text() == text.replace(
            "line 2\n", "left uncommitted\n")
        # ...but as it stands under a reattach
        edit_line(work / "api.md", 2, "left uncommitted")
        r._reattach = {"phase": "1", "session": "sess-1"}
        assert ensure() == work
        assert "left uncommitted" in (work / "api.md").read_text()
        r._reattach = None

        # a Reset wiped the scratch root: the locked registration stays
        shutil.rmtree(r.worktree_root)
        assert ensure() == work
        assert "committed" in (work / "api.md").read_text()

        # another environment's registration holds the branch, at a path
        # that does not exist here
        sh(specs, "worktree", "unlock", str(work))
        sh(specs, "worktree", "remove", "--force", str(work))
        theirs = Path(tmp) / "env-b" / "074-P1"
        sh(specs, "worktree", "add", "-q", "--lock", "--reason",
           "slice 074 P1: env-b host-b pid 1", str(theirs), branch)
        shutil.move(str(theirs), str(Path(tmp) / "gone"))
        assert ensure() == work
        listed = sh(specs, "worktree", "list", "--porcelain")
        assert str(theirs) not in listed
        assert f"worktree {work}\n" in listed
        assert "committed" in (work / "api.md").read_text()


def test_the_shared_checkout_itself_on_the_branch_is_never_touched():
    """A hand checkout, or a run of a plugin that still branched the tree in
    place: never removed or moved — a stop."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        sh(specs, "checkout", "-qb", "phase/074-P1")
        ps = {"status": "in_progress", "stage": "review"}
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            try:
                r._ensure_worktree("1", ps, specs, "main", "phase/074-P1",
                                   "phase/074-P1")
            except Bailout as e:
                assert e.reason == "blocked"
                assert "checked out in place" in e.details
            else:
                raise AssertionError("the shared checkout's branch was taken")
        assert specs.exists()
        assert sh(specs, "rev-parse", "--abbrev-ref", "HEAD") == "phase/074-P1"


def test_a_merge_waits_out_another_gits_index_lock_and_gives_up_at_the_cap():
    lock = (128, "error: Unable to create '/specs/.git/index.lock': File "
                 "exists.\nfatal: Unable to write index.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.attempts = [lock, lock]
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0
        assert r.sleeps == [loop_git.INDEX_LOCK_WAIT] * 2

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        r.fake_git.attempts = [lock] * loop_git.MERGE_ATTEMPTS
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert f"in {loop_git.MERGE_ATTEMPTS} attempts" in bail["details"]
        assert "index.lock" in bail["details"]


# -- the branch under the record ----------------------------------------------

def test_a_second_driver_on_one_slice_is_refused():
    """The run record sits on the spec repo's shared mount and the code repo
    it branches does not, so two drivers on one slice folder rebuild each
    other's phase branches. The second one never gets that far."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        first = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert first._slice_lock.acquire() is None
        second = ScriptedLoop(slice_dir, [], repo_root=repo)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(second) == 2
        assert "another driver is running this slice" in err.getvalue()
        assert f"pid: {os.getpid()}" in err.getvalue()
        assert not (slice_dir / "state.json").exists()
        # Released — by this driver's exit or by its death — the next one
        # walks straight in.
        first._slice_lock.release()
        assert second._slice_lock.acquire() is None
        second._slice_lock.release()


def test_a_resume_is_refused_beside_a_live_driver_whose_lock_was_put_back():
    """The 2026-12-03 incident: a sweep commit tracked run.lock, and another
    session's pull put it back as a new file, which the live driver does not
    hold, so the flock read free and a second driver ran beside the first.
    The driver state.json records still runs on this host, and the resume
    refuses beside it before it reads or writes anything — attached, and
    detached, where the parent relays the refusal as its own exit 2."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lock = slice_dir / "run.lock"
        with live_process(lock) as child:
            state = resume_state(PROJECT)
            state["driver"] = driver_record(child.pid)
            (slice_dir / "state.json").write_text(json.dumps(state))
            (slice_dir / "log.txt").write_text("[03:00:00] [P1] the live run\n")
            assert loop_locks.lock_held(lock)
            put_back = slice_dir / ".run.lock.tmp"
            put_back.write_text("environment: env-a\nhost: h\npid: 1\n")
            os.replace(put_back, lock)
            assert not loop_locks.lock_held(lock)
            before = {name: (slice_dir / name).read_bytes()
                      for name in ("state.json", "log.txt")}

            r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert run_to_exit(r) == 2
            lines = err.getvalue().splitlines()
            assert lines[0] == ("Error: state.json records a driver that is "
                                f"still running this slice, though {lock} is "
                                "free:")
            assert lines[1] == (f"  env env-a  host {state['driver']['host']}"
                                f"  pid {child.pid}  started "
                                f"{state['driver']['started']}")
            assert lines[2].startswith(f"  pid {child.pid} on this host (")
            assert "is still running, started " in lines[2]
            assert lines[3].startswith("A run.lock that a git checkout, stash "
                                       "or pull put back under a live driver")
            assert lines[3].endswith(
                f"Wait for it (`run_loop.py wait {slice_dir}`), or stop it "
                f"with `kill -INT {child.pid}`, before starting another.")
            assert len(lines) == 4
            assert not r.spawned and r.script and not r.fake_git.calls
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before
            assert not (slice_dir / "bailout.json").exists()
            # released: the next driver, once the live one is gone, walks in
            fresh = loop_locks.SliceLock(lock)
            assert fresh.acquire() is None
            fresh.release()

            again = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)

            def body(started):
                again.on_start = started
                again.run()

            pid, code, text = detached_run.detach(body, again.log_path)
            assert (pid, code) == (None, 2)
            assert text.splitlines() == lines
            assert {name: (slice_dir / name).read_bytes()
                    for name in before} == before


def resumes_beside(record):
    """A resume with run.lock free and state.json recording `record` as its
    driver: whether it went on, refusing nothing, to the run's end, and put
    its own record over that one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["driver"] = record
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = run_to_exit(r)
        assert "still running" not in err.getvalue()
        return code == 0 and load_state(slice_dir)["driver"]["pid"] \
            == os.getpid()


def test_a_resume_goes_on_beside_a_recorded_driver_that_is_not_running():
    """Exited and reaped; on another host, where the flock alone speaks; a
    pid whose process started well after the record's start, reused since
    the driver died; a zombie, as a detached driver that died lingers where
    nothing reaps it."""
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    assert resumes_beside(driver_record(done.pid))
    with live_process() as child:
        assert resumes_beside(driver_record(child.pid, host="another-pod"))
        assert resumes_beside(driver_record(child.pid,
                                            started=ago(hours=1)))
    zombie = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        deadline = time.monotonic() + 10
        while (loop_locks._proc_stat(zombie.pid) or ("?",))[0] != "Z":
            assert time.monotonic() < deadline, "the child never exited"
            time.sleep(0.01)
        assert resumes_beside(driver_record(zombie.pid))
    finally:
        zombie.wait()


def test_the_run_sets_git_to_ignore_its_lock_and_goes_on_where_it_cannot():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        warned = [line for line in err.getvalue().splitlines()
                  if line.startswith("warning: ")]
        assert len(warned) == 1
        assert warned[0].startswith("warning: git is not set to ignore "
                                    "run.lock: `git rev-parse --git-path "
                                    "info/exclude` failed in ")
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        specs = Path(tmp) / "specs"
        sh(specs, "init", "-q", "-b", "main")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(ScriptedLoop(
                slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                repo_root=repo)) == 0
        assert "warning: git is not set" not in err.getvalue()
        assert loop_locks.RUN_LOCK_IGNORE in (
            specs / ".git" / "info" / "exclude").read_text().splitlines()
        sh(specs, "check-ignore", "-q", "slices/074_test_slice/run.lock")


def test_a_recorded_commit_off_the_branch_bails_rather_than_rebuilding():
    """The branch is there but no longer carries the commit the driver saw
    green on it: something rebuilt it under the run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["phases"]["1"]["gate_green_commit"] = "abc123"
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("abc123")
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work" and bail["phase"] == "1"
        assert "abc123" in bail["details"]
        assert not r.spawned and not r.fake_git.mutations("checkout")


def test_a_branch_gone_with_its_work_merged_is_stamped_not_redone():
    """The crash window between the ff-merge and the state write. The work is
    in the base branch, so the resume finishes the bookkeeping instead of
    rebuilding the branch and spending a round redoing the phase."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="merging")
        state["phases"]["1"]["gate_green_commit"] = "abc123"
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        r.fake_git.merged.add("abc123")
        assert run_to_exit(r) == 0
        assert [s[0] for s in r.spawned] == ["code-reviewer", "doc-writer",
                                             "test-agent"]
        assert "✅ DONE" in (slice_dir / "plan.md").read_text()
        assert load_state(slice_dir)["phases"]["1"]["status"] == "merged"


def test_a_kill_right_behind_a_phases_merge_keeps_the_range_it_landed():
    """The driver's own fast-forward, and the merge into a shared repo: the
    range was on record before either, so the review and the docs have the
    phase's diff."""
    for shared, pid in ((False, "1"), (True, "2")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            branch = f"phase/074-P{pid}"

            def merged(args, branch=branch):
                if args[0] == "merge" and branch in args:
                    raise KeyboardInterrupt

            def chart(loop, sib=sib, shared=shared):
                where = (Path(loop.state["phases"]["2"]["worktree"])
                         if shared else sib)
                commit_file(where, "chart.yaml", "chart: 2\n", "P2: the chart")

            steps = [coded(repo, sib)[0], (*V["exec_done"], chart),
                     V["review_signoff"], V["doc_done"],
                     (*V["test_clean"], pushes_the_slice(repo, sib))]
            r = RealGitLoop(slice_dir, steps, repo_root=repo)
            git, attempt = r.git, r._git_attempt

            def ran(*args, git=git, merged=merged, **kw):
                out = git(*args, **kw)
                merged(args)
                return out

            def attempted(*args, attempt=attempt, merged=merged, **kw):
                out = attempt(*args, **kw)
                merged(args)
                return out

            r.git, r._git_attempt = ran, attempted
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib, on=shared: (
                    {sib.resolve()} if on else set())):
                assert run_to_exit(r) == 130
                assert load_state(slice_dir)["phases"][pid]["landed"] is None
                r2 = RealGitLoop(slice_dir, r.script, resume=True,
                                 repo_root=repo)
                assert run_to_exit(r2) == 0 and not r2.script
            landed = load_state(slice_dir)["phases"][pid]["landed"]
            root = sib if shared else repo
            assert landed == {"root": str(root),
                              "base": sh(root, "rev-parse", "main~1"),
                              "head": sh(root, "rev-parse", "main")}
            assert "landing" not in load_state(slice_dir)["phases"][pid]
            for role in ("code-reviewer", "doc-writer"):
                prompt = next(p for who, p in r2.prompts if who == role)
                assert "no range on record" not in prompt
                assert f"P{pid}: 1 file changed" in prompt


def test_a_pending_phase_never_deletes_a_branch_the_run_cannot_account_for():
    """`git branch -D` on a name the record knows nothing about, carrying
    commits the base has not got, would drop them without a word."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.ahead["main..phase/074-P1"] = "2"
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work"
        assert "2 commit(s)" in bail["details"]
        assert not [c for _, c in r.fake_git.mutations("branch")
                    if c[1] == "-D"]


# -- follow-up generations ----------------------------------------------------

def test_generation_bar_carries_trivia_rider():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert GEN_BAR_OPENING in test_prompt
        assert "mechanical residue" in test_prompt
        # the rider promises no cover the loop does not have: nothing sweeps
        # that commit, and a push of Acceptance's own may carry it
        assert ("The driver's full test run does not run again for that "
                "commit, and a push your own procedure doc orders may carry "
                "it") in test_prompt


def test_a_cards_list_in_a_verdict_is_logged_and_dropped():
    """A pre-0.5.0 register on an installed clone still emits `cards`; the
    real _spawn takes the verdict, notes the list once, and moves on — no
    protocol failure."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "built",
                             "cards": ["stale line pointer in D31"]}),
            ("code-reviewer", {"outcome": "signoff", "summary": "ok"}),
            ("doc-writer", {"outcome": "done", "summary": "docs"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert "verdict carried a `cards` list — ignored" in log
        assert "cards" not in load_state(slice_dir)
        assert "stale line pointer" not in load_report(slice_dir)


GEN_BAR_OPENING = "What you append now is the first of at most"


def test_each_generation_bar_names_the_cap_and_what_follows_it():
    """The test agent is told which follow-up generation of the cap it
    appends in, and that work appended past the last stops the run for the
    operator."""
    cap = driver_config.GENERATION_CAP

    def bar(generation):
        return flat(run_loop.RunLoop._generation_bar(
            types.SimpleNamespace(state={"generation": generation}), True))

    first, second, spent = map(bar, range(3))
    assert first.startswith(
        f"{GEN_BAR_OPENING} {cap} follow-up generations, and work appended "
        "past the last one stops the run for the operator. Append a phase "
        "only for")
    assert second.startswith(
        f"What you append now is the second follow-up generation of at most "
        f"{cap}: append blocking work only")
    assert "A generation after this one bails to the operator" in second
    assert spent.startswith(
        f"The {cap} follow-up generations are spent: a phase you append now "
        "stops the run for the operator.")
    assert bar(3) == spent
    assert "{" not in first + second + spent


def test_test_phase_findings_loop_with_rising_bar_then_third_generation_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "broken flow"},
             append_phase("f1", "Fix the flow")),                # gen 1
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "still off"},
             append_phase("f2", "Fix again")),                   # gen 2
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "more"},
             append_phase("f3", "Never absorbed")),              # gen 3 → bail
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.script
        # the docs follow every phase a round appended
        assert [n for role, _, n, *_ in r.spawned if role == "doc-writer"] \
            == [1, 2, 3]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "generation_exhausted"
        assert bail["question"] is True
        test_prompts = [p for role, p in r.prompts if role == "test-agent"]
        assert GEN_BAR_OPENING in flat(test_prompts[0])
        assert "blocking work only" in test_prompts[1]
        state = load_state(slice_dir)
        assert state["generation"] == 3


def test_a_clean_round_beside_an_operators_phase_spends_no_generation():
    """The bar counts what Acceptance itself found. A phase the operator
    added while the third round ran clean runs, and Acceptance after it,
    with both generations spent."""
    code = [V["exec_done"], V["review_signoff"], V["doc_done"]]

    def finds(pid):
        return ("test-agent", {"outcome": "findings", "summary": "broken"},
                append_phase(pid, "A gap"))

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            *code, finds("2"), *code, finds("3"), *code,
            (*V["test_clean"], append_phase("4", "The operator's")),
            *code, V["test_clean"]], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert (state["generation"], state["test_rounds"]) == (2, 4)
        assert state["phases"]["4"]["status"] == "merged"
        assert whys(state)["acceptance-4"] == (
            "The plan gained P4 while acceptance ran")


def test_test_phase_prompt_routes_sub_bar_findings_to_the_report():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            V["doc_done"],
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "cards": ["cosmetic: banner typo"]}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert f"close-out report is {slice_dir / 'close-out.md'}" in prompt
        assert "goes in the close-out report" in prompt
        assert "`cards`" not in prompt
        assert "cards" not in load_state(slice_dir)


def test_test_phase_prompt_states_devlock_and_procedure_doc():
    """The devlock only in a project that has one."""
    for devlock in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(devlock=devlock))
            (slice_dir.parent.parent / "scripts").mkdir()
            script = [V["exec_done"], V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0
            prompt = flat(agent_prompt(r))
            assert f"read {repo / 'test-plan.md'} and execute it" in prompt
            assert ("The driver holds the devlock" in prompt) is devlock
            assert ("Pushing and rolling dev for this slice's verification is "
                    "pre-authorized") in prompt
            assert "Running a promotion pipeline is operator-gated" in prompt
            assert "verification.json" in prompt


# -- the full test run ----------------------------------------------------------
#
# Slice 152 reached the end of its phases with a manual known-red ("owed to
# the doc phase"), the test agent pushed "to confirm", and CI failed a build
# the tree could never pass. The driver sweeps lint+build+test per component
# once the last phase has merged: a red is routed before the slice review
# starts (red_run.py), never discovered at push time, and a run that holds
# none stands for the rest of the slice and rides the review's and Acceptance's
# dispatches as deterministic fact.

def test_gate_sweep_runs_at_loop_tail_and_is_commit_stamped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        # per component (the stub manifest has one), per verb, exactly once:
        # the record is the review's and the test dispatch's too
        assert r.sweep_calls == [(str(repo), PROJECT, v)
                                 for v in ("lint", "build", "test")]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        sweep = state["gate_sweep"]
        assert sweep["green"] is True
        assert sweep["commits"] == {str(repo): r.fake_git.head}
        assert len(sweep["results"]) == 3
        assert all(Path(res["log"]).is_file() for res in sweep["results"])


def test_gate_sweep_report_rides_the_review_and_test_dispatches():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        [review] = reviews_of(r)
        assert "loop-tail gate sweep" in review
        assert f"{PROJECT} lint → GREEN" in review
        assert str(slice_dir / "sweeps" / "r1") in review
        assert "do not re-run them to confirm it" in flat(review)
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert f"{PROJECT} test → GREEN" in test_prompt
        assert "do not re-run them to confirm it" in test_prompt
        assert "a rebase produces a tree nothing has run against" \
            in test_prompt
        assert "a branch whose gates are red is not pushed" in test_prompt


def test_a_green_full_run_stands_over_what_a_test_round_commits():
    """The acceptance round commits mechanical residue and appends a phase,
    whose merge moves the head once more: neither has the suites run again, and
    the next acceptance round is told that the tree has moved since the run."""
    def commits_and_appends(loop):
        loop.fake_git.head = "def456"
        append_phase("2", "The gap")(loop)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             commits_and_appends),
            (*V["exec_done"], lambda lp: setattr(lp.fake_git, "head",
                                                 "p2fix9")),
            V["review_signoff"], *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.sweep_calls) == 3, "one full run"
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert state["gate_sweep"]["commits"] == {str(repo): "abc123"}
        first, second = (flat(p) for role, p in r.prompts
                         if role == "test-agent")
        moved = f"{repo.name} moved since that run"
        assert moved not in first and moved in second
        assert str(slice_dir / "sweeps" / "r1") in second


def test_a_green_full_run_stands_across_a_resume():
    """The heads match, or the tree moved while the run was stopped: the
    resume re-enters the test stage on the run on record."""
    for head in ("abc123", "def456"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                      ("test-agent", {"outcome": "blocked",
                                      "summary": "stuck"})]
            r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r1) == 3
            assert len(r1.sweep_calls) == 3
            r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                              repo_root=repo)
            r2.fake_git.head = head
            assert run_to_exit(r2) == 0
            assert r2.sweep_calls == []


# -- a run made again after a red's fix ----------------------------------------
#
# PilotApp slice 008's driver was killed in a sweep that a commit made at the
# tail owed. What was done about a red is on record before the run it owes is
# made, so a resume makes that run and repeats nothing before it. None of it
# spends a generation.

def killed_at_sweep_call(loop, n):
    """The driver dies at its sweep command number `n` (from 0), as slice
    008's was killed from outside mid-sweep."""
    real = loop._run_sweep_cmd

    def cmd(*args, **kw):
        if len(loop.sweep_calls) == n:
            raise KeyboardInterrupt
        return real(*args, **kw)
    loop._run_sweep_cmd = cmd


def killed_in_the_resweep(slice_dir, repo):
    """A first run whose test-fixer committed the fix of a red suite, killed
    in the sweep that commit owes (its second command)."""
    r = ScriptedLoop(slice_dir, [V["exec_done"], ("test-fixer", {
        "outcome": "clean", "summary": "awaited it"}, fixes_the_suite)],
                     repo_root=repo, sweep_reds={(PROJECT, "test")})
    killed_at_sweep_call(r, 4)
    with contextlib.redirect_stderr(io.StringIO()):
        assert run_to_exit(r) == 130
    return r


def test_a_resume_in_the_resweep_makes_it_and_dispatches_no_second_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        killed_in_the_resweep(slice_dir, repo)
        state = load_state(slice_dir)
        assert state["run_phase"] == "sweep"
        assert sweep_fixer_records(state)[0]["as"] == "clean"

        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.head = "fix456"   # the fixer's commit is still there
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert len(r.sweep_calls) == 3, "the fix is swept, once"
        state = load_state(slice_dir)
        assert state["generation"] == 0
        assert state["gate_sweep"]["commits"] == {str(repo): "fix456"}
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert str(slice_dir / "sweeps" / "r3") in test_prompt
        assert GEN_BAR_OPENING in test_prompt


def test_a_fix_that_turns_another_row_red_has_that_red_routed():
    """The sweep on the fixer's commit holds a red of its own, and it goes the
    way of any: a red lint is a red phase, the run after it green, and no
    generation is spent."""
    def turns_the_lint_red(loop):
        loop.fake_git.head = "def456"
        loop.sweep_reds = {(PROJECT, "lint")}

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            ("test-fixer", {"outcome": "clean", "summary": "awaited it"},
             turns_the_lint_red),
            (*V["exec_done"], mends()), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 3 and state["generation"] == 0
        assert state["gate_sweep"]["outcome"] == "green"
        [(pid, rec)] = state["red_phases"].items()
        assert (pid, rec["sweep"]) == ("2", 2)
        assert [row["verb"] for row in rec["rows"]] == ["lint"]


def test_a_phase_added_while_the_resweep_was_stopped_merges_before_it():
    """The operator's own, put in the plan while the run was down: the resume
    runs it first, and the run the fix owed is made once, on both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = killed_in_the_resweep(slice_dir, repo)
        append_phase("2", "The operator's own")(r1)

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.head = "fix456"
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "doc-writer", "test-agent"]
        assert len(r.sweep_calls) == 3
        state = load_state(slice_dir)
        assert state["known_phases"] == ["1", "2"]
        assert state["generation"] == 0


# -- a flake in the full test run: the test-fixer, then a card (AIWF-141) -----
#
# PilotApp slice 027: the frontend sweep was red twice on a spec a phase had
# already seen flake, found to be "a test race, not a product bug", and P9 was
# appended for it: two writer and review rounds and a second sweep, 72
# minutes. A red the test-fixer places before the slice or nowhere, and cannot
# settle, is a card request in the close-out report, never a phase.

def test_a_red_the_fixer_places_elsewhere_and_cannot_settle_is_a_card_request():
    """Before the slice, or nowhere: noted, its card asked for, no phase and
    no second full test run, and the review and Acceptance go on over it."""
    for placed, headline in (
            ("before_slice", "fail, and did before this slice"),
            ("unplaced", "fail, and nobody could tell since when")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            fixer = ("test-fixer", {"outcome": "issues", "placed": placed,
                                    "summary": "the page refetches"})
            script = [V["exec_done"], fixer, V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo,
                             sweep_reds={(PROJECT, "test")})
            assert run_to_exit(r) == 0
            assert not r.script
            assert "code-writer" not in [role for role, *_ in r.spawned[2:]]
            state = load_state(slice_dir)
            assert state["generation"] == 0 and "red_phases" not in state
            assert state["sweep_runs"] == 1, "nothing moved: nothing to sweep"
            assert state["noted_reds"] == [{
                "repo": str(repo), "component": PROJECT, "sweep": 1,
                "placed": placed, "entry": "B1", "head": r.fake_git.head,
                "logs": [str(slice_dir / "sweeps" / "r1"
                             / f"repo_{PROJECT}_test.log")]}]
            entry, route = the_one_entry(slice_dir)
            assert route == "card:author"
            assert entry["kind"] == "defect"
            assert entry["headline"] == f"repo/{PROJECT}'s tests {headline}"
            assert entry["labels"] == {**red_measurement.FLAKE_LABELS,
                                       "repo": repo.name}
            assert entry["proposal"].startswith("card: ")
            shown = flat(entries_in_full(slice_dir))
            assert "The test-fixer's round (r1) answered `issues`: the page " \
                "refetches" in shown
            # the row stays red, noted: the review and Acceptance read
            # that, not a red that owes a phase
            for role in ("code-reviewer", "test-agent"):
                prompt = next(p for rl, p in r.prompts if rl == role)
                assert (f"{PROJECT} test → RED, noted (close-out B1) — ") \
                    in prompt
                assert "It does not block the push" in flat(prompt)
                assert ("Every row that ran, but those a ruling covers or "
                        "marked noted, is GREEN") in flat(prompt)
            log = (slice_dir / "log.txt").read_text()
            assert ("close-out B1 asks for its card; the run goes on over it"
                    ) in log


def test_a_flake_whose_fix_did_not_hold_is_carded_and_not_fixed_twice():
    """One fixer round per suite per run: red again on the fixer's own commit,
    and again passing on its re-run, the suite goes to the card, not to a
    second round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE]), (1, [T_RACE])]})
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned].count("test-fixer") == 1
        state = load_state(slice_dir)
        assert state["generation"] == 0 and "red_phases" not in state
        assert state["sweep_runs"] == 2
        [rec] = sweep_fixer_records(state)
        assert (rec["round"], rec["as"], rec["sweep"]) == (1, "clean", 1)
        row = next(row for row in state["gate_sweep"]["results"]
                   if row["verb"] == "test")
        assert state["noted_reds"] == [{
            "repo": str(r.repo_root), "component": PROJECT, "sweep": 2,
            "placed": "unplaced", "entry": "B1", "head": "fixer1",
            "logs": [row["log"], row["rerun"]["log"]]}]
        entry, route = the_one_entry(slice_dir)
        assert route == "card:author"
        assert entry["headline"] == (f"repo/{PROJECT}'s tests are flaky, and "
                                     "nobody made them deterministic")
        shown = flat(entries_in_full(slice_dir))
        assert f"red in full test run r2, on `{APP_TEST}`" in shown
        assert "The test-fixer's round (r1, on full test run r1) answered " \
            "`clean`: the new order" in shown
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert ", noted (close-out B1) — " in test_prompt


def test_a_noted_red_is_red_again_on_a_commit_nobody_judged():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "green": False, "log": "t.log",
               "duration_s": 1}
        r.state = {"noted_reds": [{"repo": str(repo), "component": PROJECT,
                                   "sweep": 1, "placed": "unplaced",
                                   "head": "abc123", "entry": "B1"}]}
        noted = r._ruled_rows([row], {str(repo): "abc123"})
        moved = r._ruled_rows([row], {str(repo): "def456"})
        assert noted == [("noted", None)] and moved == [("red", None)]
        assert r._sweep_reds({"results": [row],
                              "commits": {str(repo): "abc123"}}) == []
        assert r._sweep_reds({"results": [row],
                              "commits": {str(repo): "def456"}}) == [row]


# -- a flake the fixer places in the slice owes a phase (AIWF-294) -----------
#
# PilotApp slice 039: a product regression was ruled a flake on a re-run that
# passed, the fixer named the product side and handed back `issues`, and the
# card it became let the branch go out red. The fixer's measurement routes it:
# placed in the slice, the red is a red phase's, and no card.

IN_SLICE = ("test-fixer", {"outcome": "issues", "placed": "in_slice",
                           "summary": "red 6 of 10 on main, 0 of 10 on "
                                      "base123: P1's pool deadlocks"})


def fixes_in_p2(loop):
    """The red phase's effect: its merge moves HEAD and the suite is green on
    it."""
    loop.fake_git.head = "p2fix9"
    loop.sweep_reds.discard((PROJECT, "test"))


def test_a_flake_the_fixer_places_in_the_slice_is_a_red_phase_and_no_card():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], IN_SLICE, (*V["exec_done"], fixes_in_p2),
                  V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE])]})
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer",
            "doc-writer", "test-agent"]
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["placed"], rec["as"]) == ("in_slice", "issues")
        assert state["generation"] == 0
        assert state["phases"]["2"]["status"] == "merged"
        assert "noted_reds" not in state
        assert not (slice_dir / "close-out.json").exists() \
            or not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"], "no card for the slice's own red"
        # the phase is told that the re-run passed, and what the fixer
        # measured, which outweighs it
        section = plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2")
        assert "- its re-run (flaky: passed on re-run; " in section
        assert ("- The test-fixer's round (r1) answered `issues`: "
                f"{IN_SLICE[1]['summary']}") in section
        log = (slice_dir / "log.txt").read_text()
        assert (f"[test-fixer] repo/{PROJECT} test → `issues`: it placed the "
                "red in_slice\n") in log


def test_a_resume_after_an_in_slice_placement_goes_on_in_its_red_phase():
    """Killed in the red phase's writer, and killed before the phase was in
    the plan: the resume runs that phase, with no second fixer round."""
    def killed(*args):
        raise KeyboardInterrupt

    for in_the_writer in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r1 = ScriptedLoop(slice_dir, [
                V["exec_done"], IN_SLICE,
                *([(*V["exec_done"], killed)] if in_the_writer else [])],
                repo_root=repo, sweep_reds={(PROJECT, "test")})
            if not in_the_writer:
                r1._append_phases = lambda kind, why, records, *_: (
                    killed() if kind == "red" and records else False)
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r1) == 130
            state = load_state(slice_dir)
            assert state["red_phases"]["2"]["appended"] is in_the_writer
            assert sweep_fixer_records(state)[0]["placed"] == "in_slice"

            r = ScriptedLoop(slice_dir, [
                (*V["exec_done"], fixes_in_p2), V["review_signoff"], *TAIL],
                resume=True, repo_root=repo, sweep_reds={(PROJECT, "test")})
            assert run_to_exit(r) == 0
            assert not r.script
            assert (r.spawned[0][0], r.spawned[0][1]) == ("code-writer", "2")
            assert IN_SLICE[1]["summary"] in r.prompts[0][1]
            assert load_state(slice_dir)["sweep_runs"] == 2


def test_sweep_targets_exclude_the_spec_repo_and_manifestless_repos():
    with tempfile.TemporaryDirectory() as tmp:
        sib_m = make_sibling(tmp, name="WithManifest")
        sib_n = make_sibling(tmp, name="NoManifest", manifest=False)
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(sib_m): "main",
                             str(sib_n): "main", str(specs): "main"}}
        assert sorted(str(t) for t in r._sweep_targets()) \
            == sorted([str(repo), str(sib_m)])


def test_sweep_with_no_targets_reports_unverified():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".kubecoder" / "project.yaml").unlink()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert r.sweep_calls == []
        assert load_state(slice_dir)["gate_sweep"]["results"] == []
        assert "unverified" in reviews_of(r)[0]


def test_a_sweep_row_that_ran_nothing_is_neither_green_nor_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, sweep_rcs={(PROJECT, "lint"): 3})
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        sweep = state["gate_sweep"]
        assert sweep["outcome"] == "green" and sweep["green"] is True
        assert {row["verb"]: (row["outcome"], row["green"])
                for row in sweep["results"]} == {
            "lint": ("nothing_ran", False), "build": ("green", True),
            "test": ("green", True)}
        row = next(h for h in state["history"] if h["role"] == "sweep")
        assert row["outcome"] == "green"
        assert row["summary"] == "3 command(s), 1 of them ran nothing"
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert f"{PROJECT} lint → nothing ran — " in prompt
            assert f"{PROJECT} test → GREEN — " in prompt
            flat = prompt.replace("\n", " ")
            assert "Every row that ran is GREEN" in flat
            assert "A `nothing ran` row found nothing to run" in flat


def test_a_sweep_in_which_nothing_ran_reads_as_unverified():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo,
                       sweep_rcs={(PROJECT, verb): 3
                                  for verb in gate_commands.SWEEP_VERBS})
        assert run_to_exit(r) == 0
        sweep = load_state(slice_dir)["gate_sweep"]
        assert sweep["outcome"] == "nothing_ran" and sweep["green"] is False
        [review] = reviews_of(r)
        assert f"{PROJECT} build → nothing ran" in review
        assert run_loop.SWEEP_STANCE_NONE in review
        assert "GREEN" not in review and "RED row" not in review


def test_a_red_row_beside_one_that_ran_nothing_is_a_red_sweep():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], *RED_TAIL],
                       repo_root=repo, sweep_rcs={(PROJECT, "lint"): 3,
                                                  (PROJECT, "test"): 1})
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["gate_sweep"]["outcome"] == "red"
        assert not r.script, "the red had its fixer"
        [review] = reviews_of(r)
        assert f"{PROJECT} lint → nothing ran" in review
        assert f"{PROJECT} test → RED (reproduced), noted (" in review


def test_a_sweep_recorded_before_rows_had_an_outcome_still_reads():
    """A resume takes the recorded sweep as it stands — one an older plugin
    wrote carries `green` alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "green": False, "log": "t.log"}
        old = {"commits": {str(repo): "abc123"}, "green": False,
               "results": [row, {**row, "verb": "lint", "green": True,
                                 "log": "l.log"}]}
        assert r._sweep_reds(old) == [row]
        block = r._sweep_block(old, "GREEN-STANCE")
        assert f"{PROJECT} test → RED — t.log" in block
        assert f"{PROJECT} lint → GREEN — l.log" in block


# -- a test row of the full test run keeps its files; a red one re-runs (AIWF-94)
#
# The sweep kept kc's lines alone. A ModernAppTemplate repo's frontend suite
# overwrote the backend's test_results.md at the repo root; a session's own
# re-run deleted Playwright's test-results/ minutes after; and nothing said
# whether a red reproduced — a flake got a phase appended, and another
# "flake" was a real bug. Every test row now keeps the files its run wrote,
# and a red one re-runs once and stays red either way: whole here, where the
# suite lists no failing tests.

def test_a_red_sweep_test_row_that_passes_its_rerun_is_red_and_flaky():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [V["exec_done"], *RED_TAIL],
                         repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 0]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert run_to_exit(r) == 0
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        # the whole component, the same command, once more — and only once
        assert r.sweep_argvs.count(test_argv) == 2
        state = load_state(slice_dir)
        sweep = state["gate_sweep"]
        assert sweep["outcome"] == "red" and sweep["green"] is False
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["green"] is False
        rerun = row["rerun"]
        assert rerun["outcome"] == "green"
        out_dir = slice_dir / "sweeps" / "r1"
        assert rerun["log"] == str(out_dir / f"repo_{PROJECT}_test_rerun.log")
        assert Path(rerun["log"]).is_file()
        assert isinstance(rerun["duration_s"], int)
        assert rerun["artifacts"] == [] and row["artifacts"] == []
        summary = next(h for h in state["history"]
                       if h["role"] == "sweep")["summary"]
        assert summary == f"repo/{PROJECT} test (flaky)"
        assert f"full test run r1 → RED (repo/{PROJECT} test (flaky))" \
            in out.getvalue()
        # the fixer has both runs; whoever goes on over it, that it is noted
        fixer = fixer_prompt(r)
        assert f"- the full test run: {row['log']}\n" in fixer
        assert (f"- its re-run (flaky: passed on re-run): {rerun['log']}\n"
                ) in fixer
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            assert (f"  - {PROJECT} test → RED (flaky: passed on re-run), "
                    f"noted (close-out B1) — {row['log']}\n") in prompt
        assert "test → RED (flaky: passed on re-run) after its re-run" \
            in (slice_dir / "log.txt").read_text()


def test_a_red_sweep_test_row_that_fails_its_rerun_is_reproduced():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 1]})
        sweep, out = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["rerun"]["outcome"] == "red"
        assert f"full test run r1 → RED (repo/{PROJECT} test (reproduced))" in out
        assert red_facts_of(r, sweep)[0][1] == (
            f"- its re-run (reproduced): {row['rerun']['log']}")


def test_a_sweep_rerun_that_times_out_is_recorded_not_bailed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, TIMED_OUT]})
        sweep, out = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and row["green"] is False
        assert row["rerun"]["outcome"] == "timeout"
        assert sweep["outcome"] == "red"
        assert f"repo/{PROJECT} test (re-run timed out)" in out
        assert red_facts_of(r, sweep)[0][1] == (
            f"- its re-run (re-run timed out): {row['rerun']['log']}")
    # the first run's timeout still bails, as before
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [TIMED_OUT]})
        try:
            run_sweep(r, repo)
        except Bailout as e:
            assert e.reason == "timeout"
        else:
            raise AssertionError("a first run that timed out did not bail")
    # and a re-run kc refuses as a usage error is the driver bug it always is
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 2]})
        try:
            run_sweep(r, repo)
        except Bailout as e:
            assert e.reason == "protocol_failure"
            assert "test_rerun.log" in e.details
        else:
            raise AssertionError("a re-run's rc 2 did not bail")


def test_each_test_row_keeps_the_test_results_md_its_own_run_wrote():
    """ModernAppTemplate: backend and frontend both write the repo root's
    test_results.md, so each is copied before the next suite runs; a
    component whose suite writes none is never handed another's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        root_md = repo / gate_output.TEST_RESULTS_NAME
        stale = repo / "worker" / gate_output.TEST_RESULTS_NAME
        stale.parent.mkdir()
        stale.write_text("worker: from some earlier run")
        os.utime(stale, (LONG_AGO, LONG_AGO))
        components = {"backend": repo / "backend",
                      "frontend": repo / "frontend",
                      "worker": repo / "worker"}
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("backend", "test"): [
                suite_writes(1, {root_md: "backend: test_login failed"}),
                suite_writes(1, {root_md: "backend: test_login failed again"})],
            ("frontend", "test"): [
                suite_writes(0, {root_md: "frontend: all passed"})],
        })
        sweep, _ = run_sweep(r, repo, components)
        out_dir = slice_dir / "sweeps" / "r1"
        backend = sweep_row(sweep, "backend")
        kept = out_dir / "repo_backend_test_results.md"
        kept_rerun = out_dir / "repo_backend_test_results_rerun.md"
        assert backend["artifacts"] == [str(kept)]
        assert kept.read_text() == "backend: test_login failed"
        assert backend["rerun"]["artifacts"] == [str(kept_rerun)]
        assert kept_rerun.read_text() == "backend: test_login failed again"
        # a green row keeps its own too
        frontend = sweep_row(sweep, "frontend")
        assert frontend["artifacts"] == [
            str(out_dir / "repo_frontend_test_results.md")]
        assert (out_dir / "repo_frontend_test_results.md").read_text() \
            == "frontend: all passed"
        # the worker's suite wrote nothing: neither its own stale file nor
        # the frontend's, a moment old at the root, is its
        assert sweep_row(sweep, "worker")["artifacts"] == []
        assert not (out_dir / "repo_worker_test_results.md").exists()
        # whoever has the red is told of its row's copies, no other row's
        evidence, _ = red_facts_of(r, sweep, "backend")
        assert evidence[-1] == f"- copied: {kept}, {kept_rerun}"


def test_the_component_directory_is_looked_in_before_the_repo_root():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        name = gate_output.TEST_RESULTS_NAME
        components = {"docs": repo / "docs", "legacy": repo / "legacy"}
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("docs", "test"): [suite_writes(0, {
                repo / "docs" / name: "docs: its own",
                repo / name: "docs: at the root"})],
            # written by the run, but back-dated: older than its start
            ("legacy", "test"): [suite_writes(
                0, {repo / "legacy" / name: "legacy: back-dated"},
                mtime=LONG_AGO)],
        })
        sweep, _ = run_sweep(r, repo, components)
        out_dir = slice_dir / "sweeps" / "r1"
        assert (out_dir / "repo_docs_test_results.md").read_text() \
            == "docs: its own"
        assert sweep_row(sweep, "legacy")["artifacts"] == []


def test_a_red_test_row_keeps_its_test_results_dir_within_the_cap():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        results = repo / "frontend" / gate_output.TEST_RESULTS_DIR
        old = results / "old-run" / "trace.zip"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"t" * 20)
        os.utime(old, (LONG_AGO, LONG_AGO))
        spec = results / "login-spec-chromium"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "x" * 10,
                                 spec / "test-failed-1.png": b"p" * 50,
                                 spec / "video.webm": b"v" * 500}),
                suite_writes(1, {spec / "error-context.md": "again"})],
        })
        with patched(gate_output, TEST_RESULTS_DIR_CAP=100):
            sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        out_dir = slice_dir / "sweeps" / "r1"
        row = sweep_row(sweep, "frontend")
        kept = out_dir / "repo_frontend_test-results"
        assert row["artifacts"] == [str(kept)]
        copied = kept / "login-spec-chromium"
        assert (copied / "error-context.md").read_text() == "x" * 10
        assert (copied / "test-failed-1.png").is_file()
        # the cap: the smallest first, the video left out and logged
        assert not (copied / "video.webm").exists()
        log = (slice_dir / "log.txt").read_text()
        assert f"{results} is over the" in log and "MB cap" in log
        assert ("2 file(s) copied, a failed test's first, smallest first; "
                "1 (0.0 MB) left out") in log
        # a file no run here wrote is not this one's
        assert not (kept / "old-run").exists()
        # still red on its re-run: that run's own files, in a folder of its own
        kept_rerun = out_dir / "repo_frontend_test-results_rerun"
        assert row["rerun"]["artifacts"] == [str(kept_rerun)]
        assert sorted(p.name for p in kept_rerun.rglob("*") if p.is_file()) \
            == [".gitignore", "error-context.md"]
        assert (kept_rerun / "login-spec-chromium"
                / "error-context.md").read_text() == "again"


def test_a_failed_tests_files_are_copied_before_smaller_passing_ones():
    """AIWF-170: PilotApp slice 038's sweep r2 left the failing test's
    backend.log out while passing tests' smaller logs filled the cap. A
    folder holding error-context.md is a failed test's: its files go first,
    its largest included, and the passing tests' fill what is left."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        results = repo / "frontend" / gate_output.TEST_RESULTS_DIR
        failed = results / "late-spec-chromium"
        passed = [results / f"early-spec-{n}-chromium" for n in range(3)]
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {
                    failed / "error-context.md": "e" * 10,
                    failed / "backend.log": b"b" * 60,
                    failed / "attachments" / "frontend.log": b"f" * 5,
                    **{spec / "backend.log": b"p" * 20 for spec in passed}}),
                0],
        })
        with patched(gate_output, TEST_RESULTS_DIR_CAP=100):
            sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        kept = slice_dir / "sweeps" / "r1" / "repo_frontend_test-results"
        assert sweep_row(sweep, "frontend")["artifacts"] == [str(kept)]
        # the failed test's three files, 75 bytes, its largest — larger
        # than any passing test's — among them, a subfolder's file too
        copied = kept / "late-spec-chromium"
        assert (copied / "backend.log").read_bytes() == b"b" * 60
        assert (copied / "error-context.md").is_file()
        assert (copied / "attachments" / "frontend.log").is_file()
        # one passing test's 20 bytes fit in the 25 left; two are left out
        left = [spec.name for spec in passed
                if not (kept / spec.name / "backend.log").exists()]
        assert len(left) == 2
        log = (slice_dir / "log.txt").read_text()
        assert ("4 file(s) copied, a failed test's first, smallest first; "
                "2 (0.0 MB) left out") in log


def test_a_kept_test_results_dir_ignores_itself_in_the_spec_repo():
    """The slice folder's sweep logs are committed with it; the copied
    test-results/ are evidence for this run, not record — and may hold
    videos and traces. The test_results.md copies, small text, stay."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = Path(tmp) / "specs"
        shutil.rmtree(specs / ".git")
        sh(specs, "init", "-q", "-b", "main")
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        md = repo / gate_output.TEST_RESULTS_NAME
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "failed",
                                 spec / ".gitignore": "!*\n", md: "1 failed"}),
                suite_writes(1, {spec / "error-context.md": "failed again",
                                 md: "1 failed again"})],
        })
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        out_dir = slice_dir / "sweeps" / "r1"
        for name in ("repo_frontend_test-results",
                     "repo_frontend_test-results_rerun"):
            assert (out_dir / name / ".gitignore").read_text() == "*\n"
        status = sh(specs, "status", "--porcelain", "--untracked-files=all")
        assert "test-results" not in status
        assert "sweeps/r1/repo_frontend_test_results.md" in status
        assert "sweeps/r1/repo_frontend_test_results_rerun.md" in status
        assert "sweeps/r1/repo_frontend_test.log" in status


def test_a_test_rerun_that_passes_keeps_no_test_results_dir():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(1, {spec / "error-context.md": "failed"}),
                suite_writes(0, {spec / "trace.zip": b"passed"})],
        })
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        row = sweep_row(sweep, "frontend")
        assert row["rerun"]["outcome"] == "green"
        assert row["rerun"]["artifacts"] == []
        out_dir = slice_dir / "sweeps" / "r1"
        assert not (out_dir / "repo_frontend_test-results_rerun").exists()


def test_a_red_test_row_without_a_test_results_dir_is_no_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / "frontend" / gate_output.TEST_RESULTS_DIR).mkdir(parents=True)
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [1, 1], ("backend", "test"): [1, 1]})
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend",
                                       "backend": repo / "backend"})
        for component in ("frontend", "backend"):   # empty, then missing
            row = sweep_row(sweep, component)
            assert row["artifacts"] == [] and row["rerun"]["artifacts"] == []
        assert not list((slice_dir / "sweeps" / "r1").glob("*test-results*"))


def test_a_green_test_row_does_not_rerun_or_keep_its_test_results_dir():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / "frontend" / gate_output.TEST_RESULTS_DIR / "a-spec"
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            ("frontend", "test"): [
                suite_writes(0, {spec / "trace.zip": b"t",
                                 repo / gate_output.TEST_RESULTS_NAME: "ok"})]})
        sweep, _ = run_sweep(r, repo, {"frontend": repo / "frontend"})
        assert r.sweep_argvs.count(
            ["kc", "project", "test", "--project", "frontend"]) == 1
        row = sweep_row(sweep, "frontend")
        assert row["outcome"] == "green" and "rerun" not in row
        out_dir = slice_dir / "sweeps" / "r1"
        assert row["artifacts"] == [str(out_dir
                                        / "repo_frontend_test_results.md")]
        assert not (out_dir / "repo_frontend_test-results").exists()


def test_lint_and_build_rows_never_rerun_or_keep_files():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        spec = repo / gate_output.TEST_RESULTS_DIR / "a-spec"
        md = repo / gate_output.TEST_RESULTS_NAME
        r = SweepRunLoop(slice_dir, [], repo_root=repo, sweep_steps={
            (PROJECT, "lint"): [suite_writes(1, {md: "lint", spec / "l": "l"})],
            (PROJECT, "build"): [suite_writes(1, {md: "b", spec / "b": "b"})]})
        sweep, out = run_sweep(r, repo)
        for verb in ("lint", "build"):
            assert r.sweep_argvs.count(
                ["kc", "project", verb, "--project", PROJECT]) == 1
            row = sweep_row(sweep, PROJECT, verb)
            assert row["outcome"] == "red"
            assert "rerun" not in row and "artifacts" not in row
        assert not list((slice_dir / "sweeps" / "r1").glob("*test_results*"))
        assert not list((slice_dir / "sweeps" / "r1").glob("*test-results*"))
        assert f"RED (repo/{PROJECT} lint, repo/{PROJECT} build)" in out
        lint = sweep_row(sweep, PROJECT, "lint")
        assert r._red_facts(lint) == ([f"- the full test run: {lint['log']}"],
                                      "")


def test_a_red_row_an_accept_ruling_covers_reruns_and_carries_its_mark():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "accept app test — flaky before this slice, "
                              "ANS-7")
        r = SweepRunLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo,
                         sweep_steps={(PROJECT, "test"): [1, 0]})
        assert run_to_exit(r) == 0
        row = sweep_row(load_state(slice_dir)["gate_sweep"], PROJECT)
        assert row["rerun"]["outcome"] == "green"
        [review] = reviews_of(r)
        assert (f"{PROJECT} test → RED (flaky: passed on re-run), accepted "
                "by ruling (flaky before this slice, ANS-7) — ") in review
        # accepted is not red: no fixer had it, and nothing is noted
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        assert "marked noted" not in review


def test_sweep_rows_recorded_before_reruns_still_read():
    """A resume takes the sweep an older plugin recorded: its red rows carry
    no `rerun` and no `artifacts`, and are reds all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepRunLoop(slice_dir, [], repo_root=repo)
        old = {"commits": {str(repo): "abc123def4567"}, "outcome": "red",
               "green": False,
               "results": [{"repo": str(repo), "component": PROJECT,
                            "verb": verb, "outcome": "red", "green": False,
                            "log": f"{verb}.log", "duration_s": 3}
                           for verb in ("build", "test")]}
        assert r._sweep_reds(old) == old["results"]
        for row in old["results"]:
            assert r._red_facts(row) == ([f"- the full test run: {row['log']}"],
                                         "")
        block = r._sweep_block(old, "GREEN-STANCE")
        assert f"  - {PROJECT} build → RED — build.log\n" in block
        assert f"  - {PROJECT} test → RED — test.log\n" in block
        assert r._red_name(old["results"][1]) == f"repo/{PROJECT} test"
        assert red_measurement.rerun_mark(old["results"][1]) is None
        # one recorded with its re-run reads as it was kept
        new = {**old["results"][1], "log": "new.log",
               "rerun": {"outcome": "red", "log": "rerun.log",
                         "duration_s": 3, "artifacts": []},
               "artifacts": ["kept.md"]}
        assert r._red_facts(new) == ([
            "- the full test run: new.log",
            "- its re-run (reproduced): rerun.log", "- copied: kept.md"], "")


def test_doc_gate_sweeps_lint_build_test_fail_fast():
    """A gate after the full test run carries the same three verbs, per
    component as that runs them (AIWF-313), and fail-fast: it exists to go
    green or hand one red log to the fixer, not to report."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            log_file.write(f"{argv[2]} ran\n")
            return 1 if argv[2] == "build" else 0

        loop._doc_gate_exec = fake_exec
        ds = {"gate_runs": 0}
        green, log_path = loop._run_doc_gate(ds)
        assert not green
        assert calls == ["lint", "build"], "fail-fast: test never ran"
        text = log_path.read_text()
        assert f"$ kc project lint --project {PROJECT}" in text
        assert f"$ kc project build --project {PROJECT}" in text
        assert "$ kc project test" not in text

        calls.clear()
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or 0
        green, _ = loop._run_doc_gate(ds)
        assert green and calls == ["lint", "build", "test"]


def test_doc_gate_goes_on_past_a_verb_that_ran_nothing():
    """A repo whose components define no lint statement is not red — a nudge
    would hand the writer a failure it cannot fix."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []
        rcs = {"lint": 3}
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            argv[2]) or rcs.get(argv[2], 0)
        ds = {"gate_runs": 0}
        passed, log_path = loop._run_doc_gate(ds)
        assert passed and calls == ["lint", "build", "test"]
        assert f"nothing ran: {PROJECT} defines no lint statement" \
            in log_path.read_text()
        assert loop.state["history"][-1]["outcome"] == "green"
        rcs.update(build=3, test=3)
        passed, _ = loop._run_doc_gate(ds)
        assert passed
        assert loop.state["history"][-1]["outcome"] == "nothing_ran"
        rcs.update(test=1)
        passed, _ = loop._run_doc_gate(ds)
        assert not passed
        assert loop.state["history"][-1]["outcome"] == "red"


# -- the gate after the full test run, in another repo ------------------------

def test_a_gate_ruling_in_a_sibling_waives_its_tests_and_no_lint_or_build():
    """On one component, that one's; on the repo, every one's. Until then
    either kept the whole of the wrap-up's gate there from running."""
    for ruled, waived in (("backend", ["backend"]),
                          ("whole", ["root", "frontend", "backend",
                                     "worker"])):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp)
            r.git = types.MethodType(RunLoop.git, r)
            ran = []
            r._wrap_up_gate_exec = lambda argv, cwd, log_file, env=None, \
                ran=ran: (ran.append(f"{argv[4]} {argv[2]}") or 0)
            r.repo_root = Path(tmp) / "primary"
            sh(repo, "checkout", "-q", "-b", WRAP)
            for rel in ("frontend/App.tsx", "backend/api.py",
                        "backend/worker/job.py", "setup.cfg"):
                edit(repo, rel, "changed = 1\n")
            sh(repo, "checkout", "-q", "main")
            ruling = plan_rulings.parse_rulings(
                "## Driver rulings\n\n- gate "
                f"{ruled} — none — CI has it\n")[0][0]
            target = gate_commands.ResolvedTarget(
                ruled, "sibling" if ruled == "whole" else "project", repo,
                None, repo)
            r._current_rulings = lambda ruling=ruling, target=target: [
                (ruling, target)]
            with patched(kc_environment, load_project_dirs=split_components):
                assert r._wrap_up_sibling_gate(repo, WRAP, "main")[0]
            assert ran == [name for name in EVERY
                           if name not in [f"{c} test" for c in waived]]


def test_the_gate_of_another_repo_is_that_repos_own():
    """Delivery gates each repo of the run by the one gate: its commands run
    there, over what changed there since its greens, its tests select where
    its own `.aiworkflowrc` says so, and its greens stand there."""
    for config, selects in ((DOC_SELECTING_RC, True), (rc(), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = tail_repo(tmp, config=config)
            r.git = types.MethodType(RunLoop.git, r)
            r.repo_root = Path(tmp) / "primary"     # `repo` is a sibling
            r.repo_root.mkdir()
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            ran = []

            def execs(argv, log_file, env=None, root=None, ran=ran):
                ran.append((f"{argv[4]} {argv[2]}", root, dict(env or {})))
                return 0
            r._doc_gate_exec = execs
            ds = {"gate_runs": 4}
            with patched(kc_environment, load_project_dirs=split_components):
                def gate(r=r, ds=ds, repo=repo):
                    return RunLoop._run_doc_gate(
                        r, ds, "delivery_gate", "delivery-gate", "[delivery]",
                        at={}, root=repo)
                green, log = gate()
                assert green and log.name == "delivery_gate_r5.log"
                assert [name for name, *_ in ran] == [
                    "backend lint", "backend build", "backend test"]
                assert {root for _, root, _ in ran} == {repo}
                given = ran[-1][2]
                assert failed_tests.FAILED_TESTS_ENV in given
                assert (failed_tests.CHANGED_FILES_ENV in given) is selects
                if selects:
                    assert Path(given[failed_tests.CHANGED_FILES_ENV]).read_text() \
                        == "backend/api.py\n"
                row = r.state["history"][-1]
                assert (row["role"], row["round"], row["repo"]) == (
                    "delivery-gate", 5, str(repo))
                ran.clear()
                assert gate()[0] and ran == [], "green on this very tree"


# -- a gate after the full test run that runs a selection (AIWF-345) ------------
#
# What the run writes after its full test run has a gate of its own
# (`_run_doc_gate`), whose suites are its slowest part. A project that turns
# `[doc_gate] selection` on has each `kc project test` such a gate runs given
# the paths changed since that suite last went green whole, and its own test
# command selects; the project's CI is the next full run. A red over a selection
# is measured before its fix round, as a phase gate's is.

BOTH_SELECTING_RC = SELECTING_RC + "\n[doc_gate]\nselection = true\n"
FRONT, BACK = (f"kc project test --project {c}" for c in ("frontend",
                                                          "backend"))


class DocSelectingLoop(SelectingLoop, RealGitLoop):
    """SelectingLoop over real git whose gates after the full test run are the
    driver's own: their `kc project test` is `suites`' (component, "gate"), as
    a phase gate's is, and their lint and build are green but for the ones
    `reds` names, as `<component> <verb>`. `doc_runs` is every command it ran,
    in order: (that name, what the seam was given beside the command and its
    log). The measurement runs in the repo itself (`tree`) and in a worktree
    (`base`, `whole base`); `checkouts` is, for each run there, the tree of its
    HEAD and what git finds changed in it."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, reds=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.reds = set(reds)
        self.doc_runs = []
        self.checkouts = []

    def _doc_gate_exec(self, argv, log_file, *given):
        name = f"{argv[4]} {argv[2]}"
        self.doc_runs.append((name, given))
        if argv[2] != "test":
            return 1 if name in self.reds else 0
        return self._runs("tree", argv, self.repo_root, log_file,
                          *(given or (None,)))

    def _base_exec(self, argv, cwd, log_file, env=None):
        if Path(cwd).resolve() == self.repo_root.resolve():
            return self._runs("tree", argv, cwd, log_file, env)
        self.checkouts.append((sh(cwd, "rev-parse", "HEAD^{tree}"),
                               sh(cwd, "status", "--porcelain")))
        return super()._base_exec(argv, cwd, log_file, env)


def selecting_tail(tmp, config=DOC_SELECTING_RC, **kw):
    """tail_repo over a DocSelectingLoop, swept: (the loop, the repo), what
    the sweep ran forgotten."""
    r, repo = tail_repo(tmp, config=config, loop=DocSelectingLoop, **kw)
    r.selections.clear()
    return r, repo


def gate_record(r):
    """The record of the gate's caller, in the loop's own state, so that
    every save writes it."""
    ds = r.state["wrap_up"] = {"gate_runs": 0}
    return ds


@contextlib.contextmanager
def in_the_split(r):
    with patched(kc_environment, load_project_dirs=split_components), \
            patched(loop_git, WORKTREE_ROOT=r.worktree_root):
        yield


def doc_gate(r, ds):
    """One run of a gate after the full test run, over what a red run before it
    went by too: (green, the commands it ran)."""
    before = len(r.doc_runs)
    with in_the_split(r):
        green, _ = r._run_doc_gate(ds, **r._red_doc_selection(ds))
    return green, [name for name, _ in r.doc_runs[before:]]


def doc_measured(r, ds):
    """One run of a gate after the full test run and, on a red, its
    measurement, an older one entered in the report: (green, the measurement,
    None for a red that has none)."""
    with in_the_split(r):
        green, log_path = r._run_doc_gate(ds, **r._red_doc_selection(ds))
        m = None if green else r._measure_doc_red(ds, log_path)
        if m is not None and m["older"]:
            r._report_older_doc_red(m)
    return green, m


def log_of(r):
    return (r.slice_dir / "log.txt").read_text()


def suite_greens(r):
    """The suites' greens a later gate can take: [(component, run)]."""
    return [(g["component"], g["run"]) for g in r.state["gate_greens"]
            if g["verb"] == "test"]


def worktrees_of(repo):
    return [line for line in sh(repo, "worktree", "list",
                                "--porcelain").splitlines()
            if line.startswith("worktree ")]


def test_a_doc_gate_that_selects_nothing_is_as_it_was():
    """The switch unstated, stated false, and the phase gate's alone: the
    seam is given the command and its log, nothing of a selection is written,
    kept or said, a red is not measured, and the green after it is one of the
    suite."""
    off = rc() + "\n[doc_gate]\nselection = false\n"
    logs = []
    for config in (rc(), off, SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_SORT]), (0, [])]})
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_measured(r, ds) == (False, None)
            assert doc_gate(r, ds) == (True, ["frontend test"])
            assert r.doc_runs == [("frontend lint", ()), ("frontend build", ()),
                                  ("frontend test", ()), ("frontend test", ())]
            assert r.base_runs == [] == r.base_setups
            assert ds == {"gate_runs": 2}
            assert ("frontend", "doc-gate r2") in suite_greens(r)
            assert not any("selection" in h for h in r.state["history"])
            assert not [p.name for p in r.slice_dir.glob("doc_*")
                        if p.name not in ("doc_gate_r1.log",
                                          "doc_gate_r2.log")]
            log = log_of(r)
            assert ("[doc-phase] gate #1 running (kc project lint + build + "
                    "test, over what changed since each component's last "
                    "green)\n") in log
            assert (" — frontend lint, frontend build → GREEN; frontend test "
                    "→ RED; not run, an earlier green standing: root lint, "
                    "backend lint, worker lint, root build, backend build, "
                    "worker build, root test (sweep r1)\n") in log
            assert "a selection" not in log and "measured" not in log
            logs.append(re.sub(r"\d+s|\S*/tmp\S*|\[?\d\d:\d\d:\d\d\]?", "",
                               log))
    assert len(set(logs)) == 1, "the three log the same lines"


def test_a_doc_gate_gives_its_tests_the_paths_changed_since_the_sweep():
    """Every path of the repo that differs from the tree the sweep went green
    on, whoever's it is: an edit, a deletion, both ends of a rename, a page.
    A suite none of whose files changed takes the sweep's green."""
    for config in (DOC_SELECTING_RC, BOTH_SELECTING_RC):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config,
                                     files={"frontend/old.ts": "old\n"})
            swept = sh(repo, "rev-parse", "HEAD^{tree}")
            (repo / "frontend/old.ts").unlink()
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            (repo / "backend/api.py").rename(repo / "backend/caf\u00e9 api.py")
            edit(repo, "docs/page.md", "page, edited\n")
            ds = gate_record(r)
            green, calls = doc_gate(r, ds)
            assert green and calls == verbs("root", "frontend", "backend")[:6] \
                + ["frontend test", "backend test"]
            paths = ["backend/api.py", "backend/caf\u00e9 api.py",
                     "docs/page.md", "frontend/App.tsx", "frontend/old.ts"]
            assert r.selections == [(c, "gate", (paths, []))
                                    for c in ("frontend", "backend")]
            # beside the gate's log, by its component; no writer named a test
            out = r.slice_dir / "doc_gate_r1"
            envs = {c: {"DEV_FAILED_TESTS": f"{out}_{c}_failed-tests.txt",
                        "DEV_CHANGED_FILES": f"{out}_{c}_changed-files.txt",
                        "DEV_NAMED_TESTS": f"{out}_named-tests.txt"}
                    for c in ("frontend", "backend")}
            assert [given for _, given in r.doc_runs] == [()] * 6 + [
                (envs["frontend"],), (envs["backend"],)]
            named = Path(f"{out}_named-tests.txt")
            assert named.is_file() and named.read_text() == ""
            by = {cmd: {"changed": envs[c]["DEV_CHANGED_FILES"],
                        "named": str(named), "paths": 5, "since": "sweep r1",
                        "tree": swept}
                  for cmd, c in ((FRONT, "frontend"), (BACK, "backend"))}
            row = r.state["history"][-1]
            assert row["selection"] == {"repo": str(repo.resolve()),
                                        "cmds": [FRONT, BACK], "by": by}
            assert row["reused"]["kc project test --project worker"] \
                == "sweep r1"
            assert load_state(r.slice_dir)["wrap_up"]["gate_selection"] == by
            log = log_of(r)
            assert ("over what changed since each component's last green, its "
                    "tests a selection)\n") in log
            assert (" — root lint, frontend lint, backend lint, root build, "
                    "frontend build, backend build, frontend test (a "
                    "selection, by 5 path(s) changed since sweep r1), backend "
                    "test (a selection, by 5 path(s) changed since sweep r1) "
                    "→ GREEN; not run, an earlier green standing: worker lint, "
                    "worker build, root test, worker test (sweep r1)\n") in log
            assert (f"$ {FRONT}\n→ a selection, by "
                    f"{envs['frontend']['DEV_CHANGED_FILES']} and {named}\n") \
                in Path(f"{out}.log").read_text()


def test_a_selected_green_stands_for_the_same_tree_alone():
    """It is no green of the suite: the gate's own next run on that very tree
    takes it, a further commit has the suite run over everything since the
    sweep, and a sweep runs it whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, verbs("frontend"))
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("frontend", "lint", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        assert ds["selected_greens"] == {FRONT: {
            "tree": tree, "outcome": "green", "run": "doc-gate r1",
            "log": str(r.slice_dir / "doc_gate_r1.log")}}

        assert doc_gate(r, ds) == (True, [])
        row = r.state["history"][-1]
        assert row["reused"][FRONT] == "doc-gate r1"
        assert row["outcome"] == "green" and "selection" not in row
        assert log_of(r).splitlines()[-1].endswith(
            "frontend lint, frontend build (doc-gate r1); "
            "frontend test (doc-gate r1, a selection)")
        assert (f"$ {FRONT} → not run: GREEN in doc-gate r1, over a selection, "
                "on the same tree (its output: ") \
            in (r.slice_dir / "doc_gate_r2.log").read_text()

        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        r.selections.clear()
        green, calls = doc_gate(r, ds)
        assert green and calls == ["backend lint", "backend build",
                                   "frontend test", "backend test"]
        paths = ["backend/api.py", "frontend/App.tsx"]
        assert r.selections == [(c, "gate", (paths, []))
                                for c in ("frontend", "backend")]
        assert r.state["history"][-1]["selection"]["by"][FRONT]["since"] \
            == "sweep r1"

        r.selections.clear()
        sweep, _ = run_sweep(r, repo, split_components(repo),
                             sh(repo, "rev-parse", "HEAD"))
        assert sweep["outcome"] == "green"
        assert r.selections == [(c, "sweep", None) for c in (
            "root", "frontend", "backend", "worker")]
        assert doc_gate(r, ds) == (True, [])
        assert r.state["history"][-1]["reused"][FRONT] == "sweep r2"
        assert "frontend test (doc-gate" not in log_of(r).splitlines()[-1]


def test_a_suite_with_no_full_green_since_the_sweep_runs_whole():
    """The sweep left it red, or it ran nothing there: whole, with its list
    of failing tests alone, saying why; and that green, one of the suite, is
    what its next selection is taken from, while a suite the sweep had green
    is held against the sweep still."""
    why = "no full green of it since the full test run"
    for swept in ({("frontend", "sweep"): [(1, None)],
                   ("frontend", "sweep again"): [(1, None)]},
                  {("frontend", "sweep"): [(3, None)]}):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=swept)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_gate(r, ds) == (True, verbs("frontend"))
            assert r.selections == [("frontend", "gate", None)]
            out = r.slice_dir / "doc_gate_r1"
            assert r.doc_runs[-1] == ("frontend test", ({
                "DEV_FAILED_TESTS": f"{out}_frontend_failed-tests.txt"},))
            assert f", frontend test (whole: {why}) → GREEN" in log_of(r)
            assert (f"$ {FRONT}\n→ the whole suite: {why}\n") \
                in Path(f"{out}.log").read_text()
            assert "selection" not in r.state["history"][-1]
            assert ds["selected_greens"] == {} == ds["gate_selection"]
            assert ("frontend", "doc-gate r1") in suite_greens(r)

            edit(repo, "frontend/Page.tsx", "page\n")
            edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
            r.selections.clear()
            assert doc_gate(r, ds)[0]
            assert r.selections == [
                ("frontend", "gate", (["backend/api.py", "frontend/Page.tsx"],
                                      [])),
                ("backend", "gate", (["backend/api.py", "frontend/App.tsx",
                                      "frontend/Page.tsx"], []))]
            assert ("frontend test (a selection, by 2 path(s) changed since "
                    "doc-gate r1), backend test (a selection, by 3 path(s) "
                    "changed since sweep r1) → GREEN") in log_of(r)


def test_a_repo_no_sweep_took_in_runs_every_suite_whole():
    """And goes on doing so: no gate's own green says what another
    component's change did to a suite (`_since_sweep`)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        r.state.pop("gate_sweep")
        ds = gate_record(r)
        for n, text in ((1, "app, fixed\n"), (2, "app, fixed again\n")):
            edit(repo, "frontend/App.tsx", text)
            r.selections.clear()
            assert doc_gate(r, ds) == (True, EVERY)
            assert r.selections == [(c, "gate", None) for c in (
                "root", "frontend", "backend", "worker")]
            assert ("frontend", f"doc-gate r{n}") in suite_greens(r)
            assert ds["selected_greens"] == {}


def test_what_a_selection_cannot_be_read_of_runs_the_suite_whole():
    """A tree git cannot hash or no longer has, and a red run's paths that are
    gone. A name that is no UTF-8 is listed as git has it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        log_path = r.slice_dir / "x.log"
        odd = b"frontend/\xff.ts"
        edit(repo, os.fsdecode(odd), "odd\n")
        tree = sh(repo, "rev-parse", "HEAD^{tree}")
        assert r._doc_selection("frontend", None, log_path) == (
            None, "git could not read the tree")
        selection, why = r._doc_selection("frontend", tree, log_path)
        assert why == "" and selection["paths"] == 1
        assert Path(selection["changed"]).read_bytes() == odd + b"\n"
        # joined to a red run's, each path once
        red = {"changed": str(Path(tmp) / "red.txt")}
        Path(red["changed"]).write_bytes(odd + b"\nbackend/api.py\n")
        joined, _ = r._doc_selection("frontend", tree, log_path, red)
        assert joined["paths"] == 2
        assert Path(joined["changed"]).read_bytes() \
            == b"backend/api.py\n" + odd + b"\n"
        Path(red["changed"]).unlink()
        selection, why = r._doc_selection("frontend", tree, log_path, red)
        assert selection is None
        assert why.startswith("the red run's paths could not be read: ")
        # through the gate: a green on a tree git no longer has
        for g in r.state["gate_greens"]:
            g["tree"] = "0" * 40
        r.state["gate_sweep"]["trees"] = {str(repo.resolve()): "0" * 40}
        assert doc_gate(r, gate_record(r)) == (True, EVERY)
        assert ("frontend test (whole: git could not compare it with sweep "
                "r1's: `git diff-tree ") in log_of(r)
        assert ("frontend", "doc-gate r1") in suite_greens(r)


def test_the_doc_gates_switch_is_its_own_and_the_phase_gates_apart():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / ".aiworkflowrc"
        for text, phase, doc in (
                (rc(), False, False), (SELECTING_RC, True, False),
                (DOC_SELECTING_RC, False, True),
                (BOTH_SELECTING_RC, True, True), (None, False, False),
                (DOC_SELECTING_RC + "what = 1\n", False, False)):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            assert RunLoop._gate_selects(Path(tmp)) is phase, text
            assert RunLoop._doc_gate_selects(Path(tmp)) is doc, text
    # the phase gate and the full test run of a repo whose gates after that
    # alone select: a writer's named tests go nowhere, and a red of the full
    # test run is no selection's
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [names_tests(T_SORT), *RED_TAIL], config=DOC_SELECTING_RC,
            suites={(PROJECT, "sweep"): [(1, None)]}, tree=None)
        assert code == 0 and not r.script
        assert [s[1:] for s in r.selections] == [
            ("gate", None), ("sweep", None), ("sweep again", None)]
        state = load_state(slice_dir)
        assert "selection_reds" not in state
        assert "gate_selection" not in state["phases"]["1"]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert gate_commands.SELECTION_HINT not in writer


def test_no_gate_but_the_primary_repos_doc_gate_selects():
    """The wrap-up's gate in another repo, with the switch on in that repo's
    own file, and a sweep: the suites whole."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, BOTH_SELECTING_RC)
        assert {tuple(env) for *_, env in r.swept_envs} == {
            (failed_tests.FAILED_TESTS_ENV,)}
        # `repo` stands for a sibling: the primary is elsewhere
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
        sh(repo, "checkout", "-q", "-b", WRAP)
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        sh(repo, "checkout", "-q", "main")
        # it has the suite list its reds, which say whose they are
        listed = r.slice_dir / "wrap_up_gate_r1_backend_failed-tests.txt"
        r.kc_envs.clear()
        r.selections.clear()
        r.state["gate_greens"] = [g for g in r.state["gate_greens"]
                                  if g["run"] == "sweep r1"]
        with in_the_split(r):
            assert r._wrap_up_sibling_gate(repo, WRAP, "main", at={})[0]
        assert r.kc_envs == [
            (["kc", "project", verb, "--project", "backend"],
             {"DEV_FAILED_TESTS": str(listed)} if verb == "test" else None)
            for verb in gate_commands.SWEEP_VERBS]
        assert r.selections == [("backend", "gate", None)]
        assert ("backend", "wrap-up-gate r1") in suite_greens(r)
        assert not list(r.slice_dir.rglob("*_changed-files.txt"))


def wrap_up_branches(repo):
    """One commit to the frontend on the base, and the wrap-up's branch cut
    from it with one to the backend; the tree is on the base."""
    edit(repo, "frontend/App.tsx", "app, a fix phase's\n")
    sh(repo, "checkout", "-q", "-b", WRAP)
    edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
    sh(repo, "checkout", "-q", "main")


OF_BASE = ["frontend/App.tsx"]
OF_BOTH = ["backend/api.py", "frontend/App.tsx"]


def wrap_up_gated(r, wu):
    """The primary's gate on the wrap-up's commits: why it was left out, None
    where it was not."""
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, r.repo_root, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        return e.reason
    return None


def noted_red(r, repo, component, listed=None, printed=""):
    """The red the full test run noted for a suite: the tests its run listed,
    None where it left no list, and what it printed."""
    log = r.slice_dir / f"noted_{Path(repo).name}_{component}.log"
    log.write_text(printed)
    if listed is not None:
        failed_tests.failed_tests_path(log, component).write_text(
            "".join(f"{test}\n" for test in listed))
    r.state["noted_reds"] = [{
        "repo": str(repo), "component": component, "sweep": 1, "head": "h1",
        "entry": "B9", "logs": [str(log)]}]


def test_the_run_without_the_wrap_ups_commits_selects_by_the_paths_of_both():
    """Its green has to say that the tests that were red with them are green
    without them, so it runs live, over its own tree's paths and the red
    run's, though an earlier selection was green on that very tree."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("frontend", "gate"): [
            (0, []), (1, [T_SORT]), (1, [T_SORT]), (0, [])]})
        wrap_up_branches(repo)
        wu = gate_record(r)
        assert doc_gate(r, wu) == (True, verbs("frontend"))
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert wrap_up_gated(r, wu) == (
            f"`{FRONT}` in repo is red with its commits on two runs, and is "
            f"green without them (output in {r.slice_dir}/doc_gate_r3.log)")
        assert r.selections == [
            ("frontend", "gate", (paths, []))
            for paths in (OF_BASE, OF_BOTH, OF_BOTH, OF_BOTH)]
        row = r.state["history"][-1]
        assert (row["role"], row["outcome"], row["without"], row["repo"]) == (
            "wrap-up-gate", "green", FRONT, str(repo))
        # its green stands for no other gate
        assert wu["selected_greens"][FRONT]["run"] == "doc-gate r1"
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        # the red is the wrap-up's here, and nothing of it is measured
        assert r.base_runs == [] and "measurements" not in wu
        # one red with its commits and then green: no run without them
        r.suites[("frontend", "gate")] = [(1, [T_SORT]), (0, [])]
        wu["selected_greens"].clear()
        assert wrap_up_gated(r, wu) is None
        assert r.state["history"][-1]["role"] == "doc-gate"


def test_a_red_without_the_wrap_ups_commits_too_is_passed_over():
    """Red over the paths of both on the base as well, with a list of the
    failing tests or none: the base's, and the gate goes on to the suite
    behind it."""
    for names in (None, [T_SORT]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites={
                ("frontend", "gate"): [(1, names)] * 3})
            wrap_up_branches(repo)
            wu = gate_record(r)
            assert wrap_up_gated(r, wu) is None
            assert r.selections == [
                ("frontend", "gate", (OF_BOTH, []))] * 3 + [
                ("backend", "gate", (OF_BOTH, []))]
            bare = str(r.slice_dir / "wrap_up_gate_r1.log")
            assert wu["base_reds"] == [{
                "repo": str(repo), "cmd": FRONT, "tests": names,
                "head": sh(repo, "rev-parse", "main"), "moved": [str(repo)],
                "logs": [
                    str(r.slice_dir / "doc_gate_r1.log"),
                    str(r.slice_dir / "doc_gate_r2.log"), bare]}]
            row = r.state["history"][-1]
            assert (row["role"], row["outcome"], row["older"]) == (
                "doc-gate", "green", {FRONT: bare})
            assert (f"$ {FRONT} → not run: its red is not these commits' "
                    f"({bare})\n") in (
                        r.slice_dir / "doc_gate_r3.log").read_text()
            assert r.base_runs == [] and "measurements" not in wu


def test_a_lint_the_base_fails_too_is_passed_over_as_a_suite_is():
    """It has no list of tests, and its selection is none: run live on the
    base, and in the report as the lint it is."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, reds=["backend lint"])
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        noted_red(r, repo, "backend")
        assert wrap_up_gated(r, wu) is None
        assert [name for name, _ in r.doc_runs] == [
            "frontend lint", *["backend lint"] * 3, "frontend build",
            "backend build", "frontend test", "backend test"]
        [red] = wu["base_reds"]
        assert (red["cmd"], red["tests"]) == (
            "kc project lint --project backend", None)
        assert "noted" not in red, "the suite's note is no word on its lint"
        r._report_base_red(red)
        r._report_base_red(red)
        entry, route = the_one_entry(r.slice_dir)
        assert route == "card:author"
        assert entry["headline"] == (
            "repo/backend's lint was red under the wrap-up's gate, and "
            "without the wrap-up's commits too")


def test_the_gate_after_a_fix_covers_the_paths_it_was_red_over():
    """A fix that takes a change back drops its path from what changed since
    the full green, and by the rest alone the red test could be left out. The
    gate is Delivery's, and the red is measured before the fix, by runs that
    are no gate's."""
    config = DOC_SELECTING_RC + "\n[push]\nenabled = false\n"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, config, suites=one_suite(
            [(1, [T_SORT]), (0, [])], component="frontend",
            tree=[(1, [T_SORT])], base=[(0, [])]))
        for args in (["init", "-b", "main"],
                     ["commit", "--allow-empty", "-m", "init"]):
            sh(Path(tmp) / "specs", *args)
        close_out_store.init_report(r.slice_dir)
        r.state.update(bases={str(repo): "main"}, phases={})
        r.script.append(("test-fixer", {"outcome": "clean", "summary": "back"},
                         lambda _: edit(repo, "backend/api.py", API)))
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))

        def ran():
            """The suites a round of Delivery runs, and what each went by."""
            r.selections.clear()
            with in_the_split(r):
                assert r._deliver() is False
            return r.selections

        both = ("frontend", "gate", (["backend/api.py", "frontend/App.tsx"],
                                     []))
        assert ran() == [both, ("frontend", "tree", None),
                         ("frontend", "base", None), both]
        assert not r.script
        # with no red behind it, a gate goes by its own paths again
        edit(repo, "frontend/App.tsx", "app, fixed twice\n")
        assert ran() == [("frontend", "gate", (["frontend/App.tsx"], []))]


def test_a_doc_gate_stopped_by_a_timeout_keeps_its_selected_greens():
    """In the wrap-up a timeout is a red (AIWF-176): the run again on the
    same tree is of the suite that timed out and what it never reached."""
    def late():
        raise subprocess.TimeoutExpired(["kc"], driver_config.GATE_TIMEOUT)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={("backend", "gate"): [late]})
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        ds = gate_record(r)
        with in_the_split(r):
            green, log_path, timed_out = r._wrap_up_doc_gate(ds)
        assert (green, timed_out) == (False, True)
        assert log_path == r.slice_dir / "doc_gate_r1.log"
        assert list(ds["selected_greens"]) == [FRONT]
        assert set(suite_greens(r)) == {(c, "sweep r1") for c in (
            "root", "frontend", "backend", "worker")}
        assert ("backend", "build", "doc-gate r1") in [
            (g["component"], g["verb"], g["run"])
            for g in r.state["gate_greens"]]
        # what it selected by is on record, for the run without its commits
        assert list(ds["gate_selection"]) == [FRONT, BACK]
        assert "gate_red" not in ds
        assert doc_gate(r, ds) == (True, ["backend test"])


@still_clock
def test_the_fixes_passes_gate_selects():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            commit_file(w.repo, ".aiworkflowrc", DOC_SELECTING_RC, "selects")
            sh(w.repo, "push", "-q")
            # the run's last sweep, green on the tree the pass starts from
            tree, repo = sh(w.repo, "rev-parse", "HEAD^{tree}"), str(w.repo)
            state = load_state(w.slice_dir)
            state.update(sweep_runs=1, gate_sweep={
                "run": 1, "commits": {repo: sh(w.repo, "rev-parse", "HEAD")},
                "outcome": "green", "green": True, "trees": {repo: tree},
                "results": []}, gate_greens=[
                {"repo": repo, "component": PROJECT, "verb": verb,
                 "tree": tree, "outcome": "green", "run": "sweep r1",
                 "log": "x.log", "sweep": 1} for verb in gate_commands.SWEEP_VERBS])
            (w.slice_dir / "state.json").write_text(json.dumps(state))

        w = fixes_world(tmp, plant=plant)
        given = []

        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

            def _doc_gate_exec(self, argv, log_file, *env):
                given.append((argv[2], *env))
                return 0

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        out = w.slice_dir / "delivery_gate_r1"
        changed = Path(f"{out}_{PROJECT}_changed-files.txt")
        assert given == [("lint",), ("build",), ("test", {
            "DEV_FAILED_TESTS": f"{out}_{PROJECT}_failed-tests.txt",
            "DEV_CHANGED_FILES": str(changed),
            "DEV_NAMED_TESTS": f"{out}_named-tests.txt"})]
        assert changed.read_text() == "a.txt\n"
        state = load_state(w.slice_dir)
        row = next(h for h in state["history"] if h["role"] == "delivery-gate")
        assert row["outcome"] == "green"
        assert row["selection"]["by"][APP_TEST]["since"] == "sweep r1"
        assert state["delivery"]["gates"][str(w.repo)]["selected_greens"][
            APP_TEST]["run"] == "delivery-gate r1"
        assert (f"[delivery] gate #1 → GREEN (0s) — {PROJECT} lint, {PROJECT} "
                f"build, {PROJECT} test (a selection, by 1 path(s) changed "
                "since sweep r1) → GREEN\n") in log_of(r)
        assert sh(w.repo, "log", "-1", "--format=%s", "main") \
            == "B1: the ruled change"


def committing(rel, text):
    """A step's effect: the session commits `text` as `rel`."""
    return lambda loop: edit(loop.repo_root, rel, text)


def test_a_doc_gates_red_older_than_the_commits_is_a_card_request():
    """Its failing test is red alone on the tree and on the sweep's, and the
    gate's second run is green: measured as older, a card request in the
    close-out."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_OLD]), (0, [])], component="frontend",
            tree=[(1, [T_OLD])], base=[(1, [T_OLD])]))
        slice_dir = r.slice_dir
        close_out_store.init_report(slice_dir)
        swept = sh(repo, "rev-parse", "HEAD")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        ds = gate_record(r)
        green, m = doc_measured(r, ds)
        given = (["frontend/App.tsx"], [])
        assert r.selections == [
            ("frontend", "gate", given), ("frontend", "tree", None),
            ("frontend", "base", None), ("frontend", "gate", given)]
        assert not green and ds["gate_runs"] == 2
        assert load_state(slice_dir)["wrap_up"]["measurements"] == [m]
        assert len(worktrees_of(repo)) == 1
        logs = {"gate": str(slice_dir / "doc_gate_r1.log"),
                "rerun_tree": str(slice_dir / "delivery_measure_repo_r1_rerun_tree.log"),
                "rerun_base": str(slice_dir / "delivery_measure_repo_r1_rerun_base.log"),
                "regate": str(slice_dir / "doc_gate_r2.log")}
        text = m.pop("text")
        assert m == {
            "round": 1, "red": FRONT, "since": "sweep r1",
            "base_sha": swept, "tests": [
                {"test": T_OLD, "tree": "red", "base": "red",
                 "placed": "older"}],
            "list": str(slice_dir / "doc_gate_r1_frontend_failed-tests.txt"),
            "regate": "green", "base": None, "passed": True, "logs": logs,
            "copied": [], "older": True}
        assert (f"`{T_OLD}` red there too: older than those commits. The gate "
                "ran again and came to GREEN.") in text
        # no selection's green, and nothing the measurement ran, is recorded
        assert {run for _, run in suite_greens(r)} == {"sweep r1"}
        entry, route = the_one_entry(slice_dir)
        assert route == "card:author" and entry["kind"] == "defect"
        assert entry["headline"] == (
            "repo/frontend's tests went red before the push and on the tree "
            "of their last full green alike, and green on the gate's second "
            "run")
        shown = flat(entries_in_full(slice_dir))
        assert (f"The gate before the push went red on `{FRONT}` in repo. "
                "Its failing "
                f"test was `{T_OLD}`, run alone there: red on {swept}, the "
                "tree sweep r1 had the whole suite green on, so the red is "
                "older than the commits the gate was on.") in shown
        assert "No fix round ran, and the slice went on to its push." \
            in shown
        for what, log in (("the gate's run", logs["gate"]),
                          ("its second run", logs["regate"]),
                          ("the run on the last green tree",
                           logs["rerun_base"])):
            assert f"{what}: {log}" in shown
        assert "card: make the tests of repo/frontend deterministic" in shown


def test_a_doc_gates_red_the_commits_brought_is_measured_as_theirs():
    """Red alone on the tree and green on the last green tree is the
    commits', and red in neither is red beside the gate's other tests: both
    are measured as the commits', told which, with no second gate run."""
    for tree, base, placed, said in (
            ([T_SORT], [], "phase",
             f"`{T_SORT}` red on the tree and green there: the red of the "
             "commits since (a test they added has no run there to compare, "
             "and is theirs by that alone)"),
            ([], [], "suite_only",
             f"`{T_SORT}` red in neither: red only beside the gate's other "
             "tests, which a pass alone does not make green")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=one_suite(
                [(1, [T_SORT])], component="frontend",
                tree=[(int(bool(tree)), tree)], base=[(0, base)]))
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert r.selections == [
                ("frontend", "gate", (["frontend/App.tsx"], [])),
                ("frontend", "tree", None), ("frontend", "base", None)]
            assert not green and ds["measurements"] == [m]
            assert [t["placed"] for t in m["tests"]] == [placed]
            assert (m["older"], m["passed"], m["regate"], m["base"]) == (
                False, False, None, None)
            assert ds["gate_runs"] == 1
            out = r.slice_dir / "doc_gate_r1"
            assert m["text"] == (
                f"`{FRONT}` went red on 1 test, which the driver ran again "
                f"alone on the tree and on {m['base_sha'][:12]}, the tree of "
                f"its last full green (sweep r1): {said}. Its test command "
                "runs a selection of the project's tests, with "
                f"DEV_CHANGED_FILES={out}_frontend_changed-files.txt and "
                f"DEV_NAMED_TESTS={out}_named-tests.txt set. With "
                f"DEV_RERUN_TESTS={out}_frontend_failed-tests.txt set in place "
                "of those two, it runs the failing tests alone. Their output: "
                f"the gate's in {out}.log, the failing tests' alone on the "
                f"tree in {r.slice_dir}/delivery_measure_repo_r1_rerun_tree.log, theirs "
                f"on the last green tree in {r.slice_dir}/"
                "delivery_measure_repo_r1_rerun_base.log.")
            assert f"[delivery] measured: {m['text']}\n" in log_of(r)
            assert not (r.slice_dir / "close-out.json").exists()


def test_an_older_red_beside_another_or_red_again_is_the_commits():
    """One test of the commits' among older ones, and every test older while
    the gate's second run is red: not older, and no entry."""
    # a second gate run is owed only where every test is older
    for suites, placed, regate in (
            (one_suite([(1, [T_OLD, T_SORT])], component="frontend",
                       tree=[(1, [T_OLD, T_SORT])], base=[(1, [T_OLD])]),
             ["older", "phase"], None),
            (one_suite([(1, [T_OLD]), (1, [T_OLD])], component="frontend",
                       tree=[(1, [T_OLD])], base=[(1, [T_OLD])]),
             ["older"], "red")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, suites=suites)
            close_out_store.init_report(r.slice_dir)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            green, m = doc_measured(r, ds)
            assert not green and ds["measurements"] == [m]
            assert [t["placed"] for t in m["tests"]] == placed
            assert (m["older"], m["regate"]) == (False, regate)
            assert ("The gate ran again and came to RED." in m["text"]) \
                is (regate == "red")
            assert entries_in_full(r.slice_dir) == ""
    # the same red older twice: the entry is there once
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_OLD]), (0, [])] * 2, component="frontend",
            tree=[(1, [T_OLD])] * 2, base=[(1, [T_OLD])] * 2))
        close_out_store.init_report(r.slice_dir)
        ds = gate_record(r)
        for text in ("app, fixed\n", "app, fixed again\n"):
            edit(repo, "frontend/App.tsx", text)
            assert doc_measured(r, ds)[1]["older"] is True
        assert [m["round"] for m in ds["measurements"]] == [1, 2]
        the_one_entry(r.slice_dir)
        assert ("[delivery] the close-out report already says repo/frontend's "
                "red is older than the commits — no second entry\n") \
            in log_of(r)


def test_a_doc_gates_red_with_no_list_is_measured_by_its_selection_again():
    """No list of the failing tests, or an empty one: the gate itself runs
    again on the tree, taking the greens it had, and the selection runs on
    the last green tree by the red gate's own two files. Red there and green
    on the tree is older; else it is the commits', and its text says what the
    run there came to."""
    for names, why in ((None, "the gate's run left no DEV_FAILED_TESTS list"),
                       ([], "the gate's run went red with an empty "
                            "DEV_FAILED_TESTS list")):
        for base, setup, said in (
                ((1, names), 0, "RED, its tests not named on {there}. Nothing "
                                "tells the two reds apart: taken as older "
                                "than the commits since."),
                ((0, None), 0, "GREEN on {there}. The red is the commits' "
                               "since."),
                (None, 1, "not run on {there}. Nothing there weighs it: take "
                          "it as the commits' since.")):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo = selecting_tail(
                    tmp, base_setup_rcs=[setup], suites=one_suite(
                        [(1, names), (0, None)], component="backend",
                        whole_base=[base] if base else []))
                close_out_store.init_report(r.slice_dir)
                edit(repo, "frontend/App.tsx", "app, fixed\n")
                edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
                ds = gate_record(r)
                green, m = doc_measured(r, ds)
                given = (OF_BOTH, [])
                assert r.selections == [
                    ("frontend", "gate", given), ("backend", "gate", given),
                    ("backend", "gate", given),
                    *([("backend", "whole base", given)] if base else [])]
                if base:
                    _, env = r.kc_envs[-1]
                    out = r.slice_dir / "doc_gate_r1"
                    assert (env["DEV_CHANGED_FILES"], env["DEV_NAMED_TESTS"]) \
                        == (f"{out}_backend_changed-files.txt",
                            f"{out}_named-tests.txt")
                assert not green and ds["measurements"] == [m]
                assert m["tests"] is None and m["full_runs"] == why
                assert m["list"] is None and m["regate"] == "green"
                assert m["older"] is (base == (1, names))
                there = (f"{m['base_sha'][:12]}, the tree of its last full "
                         "green (sweep r1)")
                assert (f"The driver ran `{BACK}` again, over the same "
                        "selection: GREEN on the tree, "
                        + said.format(there=there)
                        + " The gate ran again and came to GREEN.") in m["text"]
                assert "DEV_RERUN_TESTS" not in m["text"]
                assert (f"[delivery] `{BACK}` measured by its selection "
                        f"again: {why}\n") in log_of(r)
                if m["older"]:
                    the_one_entry(r.slice_dir)
                    assert ("The same selection of its tests ran there: red on "
                            f"{m['base_sha']}") in flat(
                                entries_in_full(r.slice_dir))
                else:
                    assert entries_in_full(r.slice_dir) == ""


def test_failing_tests_the_last_green_tree_cannot_run_alone_are_measured_whole():
    """The run on the tree measured and the one there did not: the selection
    again on both, and the text still says how the tests run alone."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites=one_suite(
            [(1, [T_SORT]), (1, [T_SORT])], component="frontend",
            tree=[(1, [T_SORT])], base=[(1, None)], whole_base=[(0, None)]))
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        ds = gate_record(r)
        green, m = doc_measured(r, ds)
        assert [where for _, where, _ in r.selections] == [
            "gate", "tree", "base", "gate", "whole base"]
        assert not green and ds["measurements"] == [m]
        assert m["full_runs"] == ("its failing tests alone on the last green "
                                  "tree left no DEV_FAILED_TESTS list")
        assert (m["tests"], m["regate"], m["base"], m["passed"], m["older"]) \
            == (None, "red", "green", False, False)
        listed = r.slice_dir / "doc_gate_r1_frontend_failed-tests.txt"
        assert m["list"] == str(listed)
        assert f"With DEV_RERUN_TESTS={listed} set in place" in m["text"]


def test_a_doc_gates_red_that_is_no_selections_is_not_measured():
    """A lint, a build, and a suite that ran whole, over a list or none."""
    for kw in ({"reds": ["frontend lint"]}, {"reds": ["frontend build"]},
               {"suites": {("frontend", "sweep"): [(1, None)],
                           ("frontend", "sweep again"): [(1, None)],
                           ("frontend", "gate"): [(1, [T_SORT])]}}):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, **kw)
            edit(repo, "frontend/App.tsx", "app, fixed\n")
            ds = gate_record(r)
            assert doc_measured(r, ds) == (False, None), kw
            assert r.base_runs == [] == r.base_setups
            assert "measurements" not in ds and "gate_red" not in ds
            assert "tree" not in [where for _, where, _ in r.selections]
            assert "measured" not in log_of(r)
            assert ds["gate_runs"] == 1


def test_the_last_green_tree_is_measured_as_it_was_in_a_worktree_gone_after():
    """The sweep's own commit, or, for a suite a later gate had green whole,
    a commit of that gate's tree on no branch: the worktree holds that tree
    and no change, the failing test runs there, and the repo is left as it
    was."""
    red = {"tree": [(1, [T_SORT])], "base": [(0, [])]}
    for later in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            suites = one_suite([*([(0, [])] if later else []), (1, [T_SORT])],
                               component="frontend", **red)
            if later:
                suites.update({("frontend", "sweep"): [(1, None)],
                               ("frontend", "sweep again"): [(1, None)]})
            r, repo = selecting_tail(tmp, suites=suites)
            swept = sh(repo, "rev-parse", "HEAD")
            ds = gate_record(r)
            if later:
                edit(repo, "frontend/App.tsx", "app, fixed\n")
                assert doc_gate(r, ds)[0]
            green = sh(repo, "rev-parse", "HEAD^{tree}")
            edit(repo, "frontend/Page.tsx", "page\n")
            head = sh(repo, "rev-parse", "HEAD")
            branches = sh(repo, "branch", "--list", "--all")
            green_again, m = doc_measured(r, ds)
            assert not green_again and ds["measurements"] == [m]
            assert r.checkouts == [(green, "")]
            work = r.worktree_root / "repo" / "074-doc-gate-base"
            assert r.base_setups == [(["kc", "project", "setup"], work)]
            assert r.base_runs == [(component_argv("frontend"), work)]
            assert m["since"] == ("doc-gate r1" if later else "sweep r1")
            assert sh(repo, "rev-parse", f"{m['base_sha']}^{{tree}}") == green
            assert (m["base_sha"] == swept) is not later
            assert not work.exists()
            assert worktrees_of(repo) == [f"worktree {repo.resolve()}"]
            assert sh(repo, "branch", "--list", "--all") == branches
            assert sh(repo, "rev-parse", "HEAD") == head
            assert sh(repo, "status", "--porcelain") == ""


def test_a_red_doc_gates_test_results_are_copied_before_it_is_measured():
    """What the red run wrote, not what lay there, beside the gate's log; the
    measurement's own run empties the folder after."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def suite(rc_, names, text):
            def step():
                shutil.rmtree(results / "chat", ignore_errors=True)
                (results / "chat").mkdir(parents=True)
                (results / "chat" / "error.md").write_text(text)
                return rc_, names
            return step

        repo_root = Path(tmp) / "repo"
        results = repo_root / "backend" / "test-results"
        r, repo = selecting_tail(
            tmp, files={".gitignore": "test-results/\n"}, suites={
                **one_suite([suite(1, [T_RACE], "the gate's")],
                            component="backend",
                            tree=[suite(1, [T_RACE], "alone")]),
                ("frontend", "gate"): [lambda: (
                    suite_writes(0, {repo_root / "frontend" / "test-results"
                                     / "a.md": "green"})(), [])]})
        suite_writes(0, {results / "stale.md": "an earlier run's"},
                     mtime=LONG_AGO)()
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
        ds = gate_record(r)
        _, m = doc_measured(r, ds)
        copy_dir = r.slice_dir / "doc_gate_r1_backend_test-results"
        assert sorted(str(p.relative_to(copy_dir))
                      for p in copy_dir.rglob("*") if p.is_file()) == [
            ".gitignore", "chat/error.md"]
        assert (copy_dir / "chat" / "error.md").read_text() == "the gate's"
        assert (results / "chat" / "error.md").read_text() == "alone"
        assert list(r.slice_dir.glob("*_test-results")) == [copy_dir]
        assert m["copied"] == [str(copy_dir)]
        assert ("What the red suites left in their test-results/ folders was "
                f"copied before anything ran them again: {copy_dir}. ") \
            in m["text"]


def test_a_test_a_ruling_waives_is_said_to_run_neither_selected_nor_whole():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp)
        ruled_plan(r.slice_dir,
                   "gate frontend — Jenkins — suites need Postgres")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        r.project_dirs = split_components(repo)
        ds = gate_record(r)
        assert doc_gate(r, ds) == (True, ["frontend lint", "frontend build"])
        assert "selection" not in r.state["history"][-1]
        assert ds["selected_greens"] == {} == ds["gate_selection"]
        assert "; frontend test → WAIVED; not run, " in log_of(r)


def test_a_doc_gates_red_a_ruling_accepts_is_not_measured():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("frontend", "gate"): [(1, [T_OLD])]})
        ruled_plan(r.slice_dir,
                   "accept frontend test — red before this slice, ANS-99")
        edit(repo, "frontend/App.tsx", "app, fixed\n")
        r.project_dirs = split_components(repo)
        ds = gate_record(r)
        assert doc_measured(r, ds) == (True, None)
        assert r.selections == [("frontend", "gate",
                                 (["frontend/App.tsx"], []))]
        assert "gate_red" not in ds and "measurements" not in ds
        assert ds["selected_greens"] == {}


def test_the_wrap_up_is_told_that_no_full_run_follows_a_doc_gate_that_selects():
    """In the primary repo alone, whose gate on the wrap-up's branch is the one
    that selects; off, its check is word for word what it was. In the fixes pass
    a sibling's gate selects too, by the sibling's own file."""
    checks = ("the targeted tests of what you changed, in one process, then "
              "`kc project lint` and `kc project build` from {root}, each with "
              "`--project <component>` for the component you changed. "
              + gate_commands.NOTHING_RAN_HINT + ". Not `kc project test`: ")
    once = "the driver runs the suites once, after your hand-back."
    selects = ("after your hand-back the driver runs a selection of the "
               "suites, what the project selects from the paths changed, and "
               "no full run follows before the push. So every existing test "
               "your change can break is one of your targeted tests.")
    for config, runs in ((rc(), once), (SELECTING_RC, once),
                         (DOC_SELECTING_RC, selects)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            for root in (repo, sib):
                (root / ".aiworkflowrc").write_text(config)
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            assert r._wrap_up_gate_text(repo) \
                == checks.format(root=repo) + runs
            assert r._wrap_up_gate_text(sib) == checks.format(root=sib) + once
            assert r._wrap_up_gate_text(sib, fixes=True) \
                == checks.format(root=sib) + runs


# -- a phase that merges origin itself (AIWF-358) -----------------------------
#
# PilotApp slice 091: origin had 60 commits the driver could not take, and P7
# merged them. Its gate selected tests by the 231 paths those commits changed,
# and ran past the hour; its section of the review's diff was all of them.

class MergesOriginLoop(SelectingLoop, FetchingLoop):
    """SelectingLoop over real git, its repos with an origin."""


def merges_origin(resolved=None, own=None):
    """A code-writer round: origin/main merged into the phase's branch, the
    runbook's conflict resolved to `resolved` where there is one, then a
    commit of `own` ({path: text})."""
    def effect(loop):
        repo = loop.repo_root
        merged = subprocess.run(
            ["git", "merge", "-q", "--no-edit", "origin/main"], cwd=repo,
            capture_output=True, text=True)
        assert (merged.returncode == 1) is (resolved is not None), merged
        if resolved is not None:
            (repo / "docs" / "runbook.md").write_text(resolved)
            sh(repo, "commit", "-qam", "merge origin/main")
        for path, text in (own or {}).items():
            (repo / path).write_text(text)
            sh(repo, "add", path)
            sh(repo, "commit", "-qm", f"P1: {path}")
    return (*V["exec_done"], effect)


def moved_origin_run(tmp, writer, runbook="restart: locally\n"):
    """One phase over a main with the slice's earlier work on it (src/local.py
    and the runbook) and an origin two commits ahead, src/other.py and the
    runbook again, in a repo whose phase gates select. The slice dir, the
    loop, what main and origin/main were at the phase's start."""
    slice_dir, repo, other = real_code_slice(tmp)
    (repo / ".aiworkflowrc").write_text(
        rc(test=False, doc=False, push=False)
        + "\n[phase_gate]\nselection = true\n")
    sh(repo, "commit", "-qam", "its gates select")
    sh(repo, "push", "-q")
    sh(other, "pull", "-q")
    (repo / "docs" / "runbook.md").write_text(runbook)
    base = local_commit(repo, "src/local.py")
    if sh(repo, "status", "--porcelain"):
        sh(repo, "commit", "-qam", "local: runbook")
        base = sh(repo, "rev-parse", "HEAD")
    pushed(other, "docs/runbook.md", "restart: the script\n")
    tip = pushed(other, "src/other.py", "other\n")
    r = MergesOriginLoop(
        slice_dir, [writer, V["review_signoff"], V["test_clean"]],
        repo_root=repo)
    with patched(kc_environment, load_project_dirs=lambda cwd: {
            PROJECT: Path(cwd)}):
        assert run_to_exit(r) == 0 and not r.script
    return slice_dir, r, base, tip


def test_a_phase_that_merged_origin_selects_by_the_slices_own_changes():
    """What differs from the origin commit it took in: its own work and the
    slice's earlier phases', which now stand on origin's commits, and none of
    what those changed."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, tip = moved_origin_run(tmp, merges_origin(
            "restart: both\n", {"src/work.py": "work\n"}))
        ps = load_state(slice_dir)["phases"]["1"]
        assert r.selections[0] == (PROJECT, "gate", (
            ["docs/runbook.md", "src/local.py", "src/work.py"], []))
        assert ps["gate_selection"]["origin"] == tip
        assert gate_rows(slice_dir)[0]["selection"]["origin"] == tip
        assert ps["landed"] == {"root": str(r.repo_root), "base": base,
                                "head": sh(r.repo_root, "rev-parse", "main"),
                                "origin": tip}
        assert ("gate_r1_named-tests.txt, the paths that differ from origin's "
                f"{tip[:12]}, which the phase merged\n") \
            in (slice_dir / "log.txt").read_text()


def test_a_phase_that_merged_nothing_selects_by_its_own_range():
    """Origin is as far ahead, and the phase left it there."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, _ = moved_origin_run(
            tmp, (*V["exec_done"], cuts_and_commits({})))
        ps = load_state(slice_dir)["phases"]["1"]
        assert r.selections[0] == (PROJECT, "gate", (["src/work.py"], []))
        assert set(ps["gate_selection"]) == {"changed", "named"}
        head = sh(r.repo_root, "rev-parse", "main")
        assert ps["landed"] == {"root": str(r.repo_root), "base": base,
                                "head": head}
        assert "which the phase merged" not in \
            (slice_dir / "log.txt").read_text()
        assert review_diff(slice_dir, 1).startswith(
            f"{r.repo_root} — P1: git diff {base[:12]}..{head[:12]}\n\n"
            "src/work.py | 1 +\n")


def test_what_a_branch_merged_of_origin_is_the_last_commit_its_base_lacks():
    """Two merges give the later one; a base that took origin before the
    branch was cut has its commits, and so has a phase cut after a merge
    landed; a repo with no origin has none."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        base = local_commit(repo, "src/local.py")
        sh(repo, "checkout", "-q", "-b", "phase/074-P1")
        for name in ("one", "two"):
            tip = pushed(other, f"src/{name}.py", f"{name}\n")
            assert r._origin_merged(repo, "main", base) != tip
            sh(repo, "fetch", "-q")
            sh(repo, "merge", "-q", "--no-edit", "origin/main")
            assert r._origin_merged(repo, "main", base) == tip
        sh(repo, "checkout", "-q", "main")
        sh(repo, "merge", "-q", "--ff-only", "phase/074-P1")
        base = sh(repo, "rev-parse", "main")
        sh(repo, "checkout", "-q", "-b", "phase/074-P2")
        assert r._origin_merged(repo, "main", base) is None
        local_commit(repo, "src/more.py")
        assert r._origin_merged(repo, "main", base) is None
        sh(repo, "remote", "remove", "origin")
        assert r._origin_merged(repo, "main", base) is None


def test_the_review_reads_what_a_phase_that_merged_origin_did_itself():
    """Its resolutions and its own edits, both sides of a conflict among the
    removed lines; none of origin's commits, nor of the slice's earlier work.
    The section and the prompt's row say so."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, base, tip = moved_origin_run(tmp, merges_origin(
            "restart: both\n", {"src/work.py": "work\n"}))
        repo, text = r.repo_root, review_diff(slice_dir, 1)
        head = sh(repo, "rev-parse", "main")
        assert "src/other.py" in sh(repo, "diff", "--name-only", base, head)
        for name in ("src/other.py", "src/local.py"):
            assert name not in text, name
        for line in ("-restart: locally", "-restart: the script",
                     "+restart: both", "+work"):
            assert f"\n{line}\n" in text, line
        label = ("P1, what it did itself beside the 2 commit(s) of origin's "
                 "it merged")
        tree = text.partition(": git diff ")[2][:12]
        assert text.startswith(
            f"{repo} — {label}: git diff {tree}..{head[:12]}\n\nP1 merged "
            f"origin's {tip[:12]} into its branch. This section leaves "
            "origin's commits out: ")
        assert ("The conflicts git found:\n\nCONFLICT (content): Merge "
                "conflict in docs/runbook.md\n\ndocs/runbook.md | ") in text
        [prompt] = reviews_of(r)
        assert (f"{slice_dir / 'review' / 'diff_r1' / 'repo.diff'} ({label}: "
                "2 files changed, ") in prompt
        # the context command the prompt gives takes the section's range
        got = subprocess.run(
            f"git -C {repo} diff -U9 {tree}..{head[:12]} -- docs | "
            f"python3 {plugin_install.TOOLS_DIR / 'redact_secrets.py'} --root "
            f"{repo} {tree}..{head[:12]}", shell=True, capture_output=True,
            text=True, check=True)
        assert "+restart: both" in got.stdout


def test_a_merge_with_no_edit_of_the_phases_own_has_a_section_that_says_so():
    """Never the row that asks where the phase's work is."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, r, _, _ = moved_origin_run(tmp, merges_origin(),
                                              runbook="restart: by hand\n")
        text = review_diff(slice_dir, 1)
        assert ("Git found no conflict.\n\nThe phase made no edit of its "
                "own.\n") in text
        assert "diff --git" not in text
        [prompt] = reviews_of(r)
        assert "origin's it merged: The phase made no edit of its own.)" \
            in prompt
        assert "changed nothing in" not in prompt


def test_a_merge_git_cannot_redo_leaves_the_section_the_whole_range():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = real_code_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        base = sh(repo, "rev-parse", "HEAD")
        landed = {"root": str(repo), "base": base, "head": base}
        assert r._own_side("slice review 1", "7", landed) == ("P7", base, "")
        assert not (slice_dir / "log.txt").exists() \
            or "warning" not in (slice_dir / "log.txt").read_text()
        landed["origin"] = "f" * 40
        assert r._own_side("slice review 1", "7", landed) == ("P7", base, "")
        assert ("warning: slice review 1: P7 merged origin's ffffffffffff, "
                "and git could not redo that merge, so its section holds "
                "origin's commits too — ") \
            in (slice_dir / "log.txt").read_text()


# -- origin taken before the dev lease (AIWF-319) -----------------------------
#
# PilotApp slice 094 waited 69 minutes for the dev lease with another slice's
# push already on origin, and then rebased and ran its whole gate under it.
# Where a project with a lease turns `[devlock] take_origin` on, the driver
# takes a moved origin and sweeps the result before it takes the lease, and
# again while it waits. Real git, with a real origin and a real flock.

def leased_slice(tmp, config=None):
    """`real_code_slice` for a project with a lease, `test_phase` and
    `take_origin` on, or with `config`, and no doc phase: a run ends at its
    Acceptance, which pushes."""
    slice_dir, repo, other = real_code_slice(tmp, push=True)
    (repo / ".aiworkflowrc").write_text(
        rc(doc=False, devlock=True, take_origin=True) if config is None
        else config)
    sh(repo, "commit", "-qam", "a lease and a test phase")
    sh(repo, "push", "-q", "origin", "main")
    sh(other, "pull", "-q")
    (Path(tmp) / "specs" / "scripts").mkdir()
    return slice_dir, repo, other


@contextlib.contextmanager
def lease_held_elsewhere(slice_dir):
    """Another slice's hold on the lease, its holder note beside it; yields
    the call that lets it go."""
    scripts = slice_dir.parent.parent / "scripts"
    fd = os.open(scripts / ".devlock.lock", os.O_RDWR | os.O_CREAT, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    (scripts / "dev-holder").write_text("session: someone else\n")
    try:
        yield lambda: fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


class LeasedLoop(FetchingLoop):
    """FetchingLoop that notes, per sweep, the head it ran on and whether the
    lease was held; `in_sweep` has a call to make inside sweep `n`."""

    def __init__(self, slice_dir, script, **kw):
        super().__init__(slice_dir, script, **kw)
        self.swept = []       # (sweep, the code repo's head, lease held)
        self.in_sweep = {}
        self.fetched = []     # whether the lease was held, per fetch

    def _fetch_origin(self, root):
        self.fetched.append(self.devlock.held)
        super()._fetch_origin(root)

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        n = self.state["sweep_runs"]
        if verb == "lint":
            self.swept.append((n, sh(root, "rev-parse", "HEAD"),
                               self.devlock.held))
            if n in self.in_sweep:
                self.in_sweep[n]()
        return super()._run_sweep_cmd(root, component, verb, out_dir,
                                      component_dir)


def pushes_main(loop):
    """An acceptance round's effect: what the slice committed reaches
    origin."""
    sh(loop.repo_root, "push", "-q", "origin", "main")


def leased_script(*also, test=(pushes_main,)):
    """One phase, its review and a clean acceptance round; `also` runs in the
    reviewer's session, after the full run it was handed."""
    def reviews(loop):
        for step in also:
            step()

    def tests(loop):
        for step in test:
            step(loop)

    return [(*V["exec_done"], cuts_and_commits({})),
            (*V["review_signoff"], reviews), (*V["test_clean"], tests)]


def agent_prompt(r, nth=0):
    """The nth acceptance round's dispatch."""
    return [p for role, p in r.prompts if role == "test-agent"][nth]


@contextlib.contextmanager
def slept_clock(loop, *steps):
    """The loop's sleeps move the clock and nothing else: `time.monotonic` is
    ahead by what it slept, and the nth sleep makes `steps`' nth call."""
    real, skew, todo = time.monotonic, [0.0], list(steps)

    def sleep(seconds):
        loop.sleeps.append(seconds)
        skew[0] += seconds
        if todo:
            (todo.pop(0) or (lambda: None))()

    loop._sleep = sleep
    with patched(time, monotonic=lambda: real() + skew[0]):
        yield


def test_a_moved_origin_is_taken_and_swept_before_the_lease_and_the_agent_told():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")),
            lambda: tips.append(pushed(other, "src/two.py", "two = 2\n"))),
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        tip = tips[-1]
        head = sh(repo, "rev-parse", "main")
        # the slice's phase over origin's tip, pushed as it was swept
        assert sh(repo, "rev-parse", "main~1") == tip
        assert sh(repo, "rev-parse", "origin/main") == head
        assert [(n, sha == head, held) for n, sha, held in r.swept] == [
            (1, False, False), (2, True, False)], (
            "swept again, on what was pushed, before the lease was taken")
        # origin's commits may have changed what the repo installs
        assert [cwd for _, cwd, _ in r.setup_runs] == [repo.resolve()] * 2
        [row] = load_state(slice_dir)["test_origin"]
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": tip, "own": 1, "behind": 2,
                       "how": "rebased", "head": head, "sweep": 2}
        assert (f"- {repo}: origin/main had moved on by 2 commit(s), and "
                "before this session the driver rebased main onto origin/main "
                f"at `{tip[:12]}` and ran the gate sweep below on the "
                "result, so the rebase there and the gate after it that your "
                "procedure doc orders are owed only where origin has moved "
                "since.") in flat(agent_prompt(r))
        assert not any("before this session the driver" in p
                       for role, p in r.prompts if role != "test-agent")
        log = (slice_dir / "log.txt").read_text()
        assert ("[origin] main and origin/main had diverged in repo (1 "
                "commit(s) local, 2 on origin) — main rebased onto "
                "origin/main, ") in log
        assert log.index("[origin] main and") < log.index(
            "devlock ACQUIRED")


def test_an_origin_that_stood_still_costs_no_sweep_and_no_word():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        r = LeasedLoop(slice_dir, leased_script(), repo_root=repo)
        assert run_to_exit(r) == 0
        assert [n for n, *_ in r.swept] == [1]
        assert "test_origin" not in load_state(slice_dir)
        assert "origin/main" not in agent_prompt(r)


def test_with_the_switch_off_a_moved_origin_is_the_test_agents_alone():
    """As before there was a switch: no fetch before the round's own, no
    take, no setup or sweep again, no key and not a word in the dispatch, and
    a wait that polls and nothing else, however long."""
    if shutil.which("git") is None:
        return
    for config, leased in ((rc(doc=False, devlock=True), True),
                           (rc(doc=False), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp, config)
            seen = {}

            def moves(repo=repo, other=other, seen=seen):
                seen["was"] = sh(repo, "rev-parse", "main")
                seen["loop"].fetched.clear()
                pushed(other, "src/one.py", "one = 1\n")

            def rebases(loop, repo=repo, seen=seen):
                seen["head"] = sh(repo, "rev-parse", "main")
                seen["fetched"] = list(loop.fetched)
                sh(repo, "rebase", "-q", "origin/main")

            r = seen["loop"] = LeasedLoop(slice_dir, leased_script(
                moves, test=(rebases, pushes_main)), repo_root=repo)
            polls = 3 * loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
            with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                    r, *[None] * (polls - 1), lets_go):
                assert run_to_exit(r) == 0
            assert seen["head"] == seen["was"], config
            assert seen["fetched"] == [leased], "the round's own, one repo"
            assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
                polls if leased else 0)
            assert [n for n, *_ in r.swept] == [1]
            assert len(r.setup_runs) == 1
            assert "test_origin" not in load_state(slice_dir)
            assert "origin/main" not in agent_prompt(r)


def test_a_conflict_before_the_test_phase_is_left_whole_and_the_agent_told_why():
    """Both sides rewrote the runbook: the rebase is aborted, base and tree
    as they were, nothing is swept again, and the dispatch says the rebase is
    the agent's."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def writes(loop):
            (repo / "docs" / "runbook.md").write_text("restart: the slice\n")
            sh(repo, "commit", "-qam", "P1: the runbook")

        def looks(loop):
            seen["head"] = sh(repo, "rev-parse", "HEAD")
            seen["branch"] = sh(repo, "rev-parse", "--abbrev-ref", "HEAD")
            seen["dirty"] = sh(repo, "status", "--porcelain")
            sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")

        script = leased_script(
            lambda: seen.update(
                was=sh(repo, "rev-parse", "main"),
                tip=pushed(other, "docs/runbook.md", "restart: theirs\n")),
            test=(looks, pushes_main))
        script[0] = (*V["exec_done"], writes)
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert (seen["head"], seen["branch"], seen["dirty"]) \
            == (seen["was"], "main", "")
        assert [n for n, *_ in r.swept] == [1]
        [row] = load_state(slice_dir)["test_origin"]
        why = ("git's rebase did not finish, and the tree stands as it did "
               "(CONFLICT (content): Merge conflict in docs/runbook.md)")
        assert row == {"round": 1, "repo": str(repo), "base": "main",
                       "origin": seen["tip"], "own": 1, "behind": 1,
                       "how": "left", "head": seen["was"], "why": why}
        assert (f"- {repo}: origin/main holds 1 commit(s) the local main "
                f"lacks, up to `{seen['tip'][:12]}`, and the driver left them "
                f"out: {why}. The rebase there that your procedure doc orders "
                "is yours, and so is the gate after it.") \
            in flat(agent_prompt(r))


def origin_loop(slice_dir, repo, *more, loop=FetchingLoop):
    """A loop at Acceptance's door over the code repo, and the repos in
    `more`: their bases on record, nothing else run."""
    r = loop(slice_dir, [], repo_root=repo)
    r.project_dirs = {PROJECT: repo}
    r.state = {"phases": {}, "bases": {str(root): "main"
                                       for root in (repo, *more)}}
    return r


def test_migrations_on_both_sides_leave_the_base_before_anything_moves():
    """A test agent renumbers the slice's then, which the driver cannot. One
    side's alone are no collision, and that origin is taken."""
    if shutil.which("git") is None:
        return
    for mine, theirs, taken in (
            ("db/versions/0023_mine.py", "db/versions/0023_theirs.py", False),
            ("src/mine.py", "db/versions/0023_theirs.py", True),
            ("db/versions/0023_mine.py", "src/theirs.py", True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            with open(repo / ".aiworkflowrc", "a") as rc_file:
                rc_file.write(MIGRATIONS_RC)
            sh(repo, "commit", "-qam", "migrations named")
            sh(repo, "push", "-q", "origin", "main")
            sh(other, "pull", "-q")
            was = local_commit(repo, mine)
            tip = pushed(other, theirs, "revision = '0023'\n")
            r = origin_loop(slice_dir, repo)
            assert r._take_test_origin() is taken, (mine, theirs)
            [row] = r.state["test_origin"]
            if taken:
                assert row["how"] == "rebased"
                assert sh(repo, "rev-parse", "main~1") == tip
                continue
            assert sh(repo, "rev-parse", "main") == was
            assert sh(repo, "reflog", "main", "--format=%gs").splitlines()[0] \
                == f"commit: local: {mine}", "nothing moved it and back"
            assert (row["how"], row["why"]) == (
                "left", f"both sides add migrations, origin {theirs} and the "
                        f"slice {mine}")
            assert f"not moved: both sides add migrations, origin {theirs}" \
                in (slice_dir / "log.txt").read_text()


def test_the_take_before_the_test_phase_passes_over_what_no_push_will_carry():
    """A repo the plan holds, one with no commit of its own, a spec repo with
    an origin of its own that moved: untouched, and none is on record. And
    a project that does not push has the switch off, whatever it says."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        specs_other = with_origin(tmp, specs)
        r = origin_loop(slice_dir, repo, specs)
        before = sh(repo, "rev-parse", "main")
        pushed(other, "src/one.py", "one = 1\n")
        pushed(specs_other, "notes.md", "elsewhere\n")
        spec_commit = local_commit(specs, "mine.md")
        assert r._take_test_origin() is False      # nothing of its own
        assert sh(repo, "rev-parse", "main") == before
        mine = local_commit(repo, "src/local.py")
        plan = slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text + f"\n## Push holds\n\n- {PROJECT} — prd rolls "
                               "on this push\n")
        assert r._take_test_origin() is False      # held
        assert sh(repo, "rev-parse", "main") == mine
        assert sh(specs, "rev-parse", "main") == spec_commit
        assert "test_origin" not in r.state and not r.setup_runs
        plan.write_text(text)
        assert r._take_test_origin() is True
        assert r._takes_origin() is True
        (repo / ".aiworkflowrc").write_text(
            rc(doc=False, push=False, devlock=True, take_origin=True))
        assert origin_loop(slice_dir, repo)._takes_origin() is False


def test_a_shared_repos_base_is_merged_with_origin_before_the_test_phase():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local = local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        r = origin_loop(slice_dir, repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {repo.resolve()}):
            assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main^1", "main^2").splitlines() \
            == [local, tip]
        assert sh(repo, "log", "-1", "--format=%s", "main") \
            == "slice 074: merge origin/main before the push"
        # a repo no sweep covers still owes its own gate
        r.state["gate_sweep"] = {"commits": {}}
        assert ("before this session the driver merged origin/main into main "
                f"at `{tip[:12]}`, so the rebase there that your procedure "
                "doc orders is owed only where origin has moved since; no "
                "gate sweep covers that repo, so its gate is still yours.") \
            in flat(r._test_origin_line(1))


def test_an_abort_that_does_not_put_the_base_back_stops_the_run():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        inner = r.git
        r.git = lambda *args, **kw: ("" if "--abort" in args
                                     else inner(*args, **kw))
        try:
            r._take_test_origin()
        except Bailout as e:
            assert e.reason == "blocked"
            assert f"put main back at {was} there" in e.details
        else:
            raise AssertionError("went on over a base half taken")
        # a phase's start goes on, as it does with the switch off
        sh(repo, "rebase", "--abort")
        assert r._sync_base("1", repo, "main") is None


def test_a_fetch_that_fails_before_the_test_phase_leaves_the_refs_it_has():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        local_commit(repo, "src/local.py")
        tip = pushed(other, "src/one.py", "one = 1\n")
        sh(repo, "fetch", "-q")
        pushed(other, "src/two.py", "two = 2\n")
        r = origin_loop(slice_dir, repo)

        def no_network(root):
            raise Bailout("protocol_failure", details="git fetch origin "
                                                      "failed:\nno route")

        r._fetch_origin = no_network
        assert r._take_test_origin() is True
        assert sh(repo, "rev-parse", "main~1") == tip
        assert ("[origin] not fetched in repo, the refs it has "
                "stand — git fetch origin failed: no route") \
            in (slice_dir / "log.txt").read_text()


def test_the_wait_for_the_lease_takes_each_origin_that_moves_and_sweeps_it():
    """Origin moves before the wait and once in it. The second is met at the
    next look, DEVLOCK_WORK_EVERY on, and swept while the other slice still
    holds the lease, which is taken as that sweep ends."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []
        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n"))),
            repo_root=repo)
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: tips.append(
                    pushed(other, "src/two.py", "two = 2\n"))):
            r.in_sweep[3] = lets_go
            assert run_to_exit(r) == 0
        polls = loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * polls, (
            "no sleep between the sweep's end and the lease")
        head = sh(repo, "rev-parse", "main")
        assert sh(repo, "rev-parse", "main~1") == tips[1]
        assert [(n, held) for n, _, held in r.swept] == [
            (1, False), (2, False), (3, False)]
        assert r.swept[2][1] == head
        rows = load_state(slice_dir)["test_origin"]
        assert [(row["origin"], row["own"], row["behind"], row["sweep"])
                for row in rows] == [(tips[0], 1, 1, 2), (tips[1], 1, 1, 3)]
        # one sentence a repo: where it stands now
        prompt = flat(agent_prompt(r))
        assert prompt.count("before this session the driver") == 1
        assert f"at `{tips[1][:12]}` and ran the gate sweep below" in prompt


def test_a_base_left_in_the_wait_is_not_tried_again_on_the_same_commits():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        assert not r._take_test_origin() and not r._take_test_origin()
        log = (slice_dir / "log.txt").read_text()
        assert log.count("not moved") == 1
        assert len(r.state["test_origin"]) == 1
        # a resume tries it, and has nothing to add to the record
        again = origin_loop(slice_dir, repo)
        again.state = r.state
        assert not again._take_test_origin()
        assert (slice_dir / "log.txt").read_text().count("not moved") == 2
        assert len(r.state["test_origin"]) == 1
        # origin moving is another try: it took its line back, and is taken
        tip = pushed(other, "docs/runbook.md", "restart: by hand\n")
        assert r._take_test_origin()
        assert [(row["how"], row["behind"]) for row in r.state["test_origin"]] \
            == [("left", 1), ("rebased", 2)]
        assert sh(repo, "rev-parse", "main~1") == tip


def test_a_halt_stops_the_run_before_an_origin_is_taken():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            halt_file(tmp) as halt:
        slice_dir, repo, other = leased_slice(tmp)
        was = local_commit(repo, "src/local.py")
        r = origin_loop(slice_dir, repo)
        halt.touch()
        assert r._take_test_origin() is False    # nothing to take, no stop
        pushed(other, "src/one.py", "one = 1\n")
        try:
            r._take_test_origin()
        except run_loop.Halted as e:
            assert e.where == "before taking origin"
        else:
            raise AssertionError("took origin over the halt")
        assert sh(repo, "rev-parse", "main") == was


def test_a_red_on_a_taken_origin_is_routed_before_the_lease_over_a_stop_too():
    """The sweep on the taken head goes red while another slice holds the
    lease: nobody waits for it, and no acceptance round is handed the red. The
    run is killed as the test-fixer is to have it, and the resume gives it the
    red of that record, with no second take; then the sweep on its commit, and
    the lease."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        tips = []

        def killed(*args):
            raise KeyboardInterrupt

        def fixes(loop):
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")

        r = LeasedLoop(slice_dir, leased_script(
            lambda: tips.append(pushed(other, "src/one.py", "one = 1\n")))[:2],
            repo_root=repo)
        r._sweep_fixer_prompt = killed
        r.in_sweep[2] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir), slept_clock(r), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert not r.script and r.sleeps == []
        state = load_state(slice_dir)
        [row] = state["test_origin"]
        assert (row["origin"], row["sweep"]) == (tips[0], 2)
        assert state["gate_sweep"]["outcome"] == "red"

        r2 = LeasedLoop(slice_dir, [
            ("test-fixer", {"outcome": "clean", "summary": "followed it"},
             fixes), (*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo,
                        sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == ["test-fixer",
                                                     "test-agent"]
        assert [(n, held) for n, _, held in r2.swept] == [(3, False)]
        assert load_state(slice_dir)["test_origin"] == [row]
        prompt = agent_prompt(r2)
        assert f"{PROJECT} test → GREEN" in prompt
        assert "before this session the driver rebased main onto" \
            in flat(prompt)


def test_a_red_met_in_the_wait_for_the_lease_ends_the_wait():
    """Origin moves once more while another slice holds the lease, and breaks
    a suite. Its fixer needs no lease, so it has the red at once and not when
    that slice lets go, up to hours on; then the wait begins again."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        held = []

        def fixes(loop):
            held.append(loop.devlock.held)
            loop.sweep_reds.clear()
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "the test follows origin")
            lets_go()

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))
        script.insert(2, ("test-fixer", {"outcome": "clean",
                                         "summary": "followed it"}, fixes))
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        r.in_sweep[3] = lambda: r.sweep_reds.add((PROJECT, "test"))
        with lease_held_elsewhere(slice_dir) as lets_go, slept_clock(
                r, lambda: pushed(other, "src/two.py", "two = 2\n")):
            assert run_to_exit(r) == 0
        assert r.sleeps == [loop_locks.DEVLOCK_POLL] * (
            loop_locks.DEVLOCK_WORK_EVERY // loop_locks.DEVLOCK_POLL)
        assert held == [False]
        assert [role for role, *_ in r.spawned][2:] == ["test-fixer",
                                                        "test-agent"]
        assert [(n, was) for n, _, was in r.swept] == [
            (n, False) for n in (1, 2, 3, 4)]


def green_run_over(r, *repos):
    """A green full run on record over `repos` as they stand."""
    r.state.update(history=[], sweep_runs=1, gate_sweep={
        "run": 1, "outcome": "green", "green": True, "results": [],
        "commits": {str(root): sh(root, "rev-parse", "HEAD")
                    for root in repos}})


def test_origin_taken_into_a_repo_the_full_run_never_had_has_it_made_again():
    """A phase after the green run was the first to touch the sibling, so the
    run has no commit of it. Origin's commits there reach the push through
    the suites as they do anywhere."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        sib = Path(tmp) / "Sibling"
        (sib / ".kubecoder").mkdir(parents=True)
        (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
        sh(sib, "init", "-q", "-b", "main")
        sh(sib, "add", "-A")
        sh(sib, "commit", "-qm", "init")
        other = with_origin(tmp, sib)
        r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
        green_run_over(r, repo)
        assert r._full_run_for_push() and not r.swept, "it stands"
        local_commit(sib, "chart.yaml")
        pushed(other, "theirs.yaml", "theirs\n")
        assert r._take_test_origin() is True
        assert r._full_run_for_push()
        assert [(n, head) for n, head, _ in r.swept] == [
            (2, sh(sib, "rev-parse", "HEAD"))], "the sibling alone"
        assert set(r.state["gate_sweep"]["commits"]) == {str(repo), str(sib)}
        # a repo with no manifest has nothing for a run to cover
        shutil.rmtree(sib / ".kubecoder")
        r.state["gate_sweep"]["origin_since"] = [str(sib)]
        assert r._full_run_for_push() and len(r.swept) == 1


def test_a_run_made_again_for_origin_covers_the_repos_it_came_into():
    """Any other repo's rows, commit and trees stand as the run before had
    them, a red one the driver noted among them; so do the greens a later gate
    recorded there, which that repo's next gate takes. Of a run that held a
    red still, nothing stands."""
    if shutil.which("git") is None:
        return
    for red in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, _ = leased_slice(tmp)
            sib = Path(tmp) / "Sibling"
            (sib / ".kubecoder").mkdir(parents=True)
            (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
            sh(sib, "init", "-q", "-b", "main")
            sh(sib, "add", "-A")
            sh(sib, "commit", "-qm", "init")
            other = with_origin(tmp, sib)
            r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
            r.state.update(history=[], run_phase="delivery")
            heads = r._sweep_heads([repo, sib])
            with contextlib.redirect_stdout(io.StringIO()):
                first = r._run_gate_sweep([repo, sib], heads)
                # what a gate since had green, on a tree of its own
                local_commit(repo, "src/fix.py")
                tree, argv = r._tree_now(repo), component_argv(PROJECT)
                r._note_greens(repo, tree, [(argv, "green", "log")],
                               "delivery-gate r1")
                if red:
                    first["results"][0].update(outcome="red", verb="lint")
                local_commit(sib, "chart.yaml")
                pushed(other, "theirs.yaml", "theirs\n")
                assert r._take_test_origin()
                r.swept.clear()
                assert r._full_run_for_push()
            again = r.state["gate_sweep"]
            ran = {str(sib), str(repo)} if red else {str(sib)}
            assert {head for _, head, _ in r.swept} == {
                sh(root, "rev-parse", "HEAD") for root in ran}
            assert again["run"] == 2
            assert r.state["run_phase"] == "delivery", "the wait's own"
            if red:
                assert "since" not in again
                continue
            assert again["commits"] == {
                str(repo): heads[str(repo)],
                str(sib): sh(sib, "rev-parse", "HEAD")}
            assert again["since"] == {str(repo.resolve()): 1}
            assert [row for row in again["results"]
                    if row["repo"] == str(repo)] == [
                row for row in first["results"] if row["repo"] == str(repo)]
            found = next(r._since_sweep(
                str(repo.resolve()), PROJECT, "test",
                r._green_rows(str(repo.resolve()), PROJECT, "test")))
            assert found[0] == tree and found[1]["run"] == "delivery-gate r1"


def test_the_commit_before_the_slice_is_on_origins_side_once_it_is_taken():
    """Held against the one its first phase was cut from, a red origin's
    commits brought would be the slice's own (review of W2)."""
    if shutil.which("git") is None:
        return
    for before, merged in ((False, False), (True, False), (False, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            if before:          # one of the operator's own, never pushed
                local_commit(repo, "src/older.py")
            start = sh(repo, "rev-parse", "main")
            mine = local_commit(repo, "src/slice.py")
            r = origin_loop(slice_dir, repo)
            r.state["phases"] = {"1": {"status": "merged", "landed": {
                "root": str(repo), "base": start, "head": mine}}}
            assert r._slice_start(repo) == start
            tip = pushed(other, "src/one.py", "one = 1\n")
            r._works_in_worktree = lambda root, merged=merged: merged
            assert r._take_test_origin()
            now = r._slice_start(repo)
            assert now == (sh(repo, "rev-parse", "main~1") if before else tip)
            names = sh(repo, "ls-tree", "-r", "--name-only", now).split()
            assert "src/one.py" in names and "src/slice.py" not in names
            assert ("src/older.py" in names) is before
            assert r._starts_line().count(now) == 1
            # once the slice is on origin, no later commit there is without it
            sh(repo, "push", "-q", "origin", "main")
            local_commit(repo, "src/more.py")
            sh(other, "pull", "-q", "--rebase")
            pushed(other, "src/two.py", "two = 2\n")
            assert r._take_test_origin()
            assert r._slice_start(repo) == now


def test_a_noted_red_is_known_by_its_tests_or_by_nothing_that_tells_them_apart():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)

        def ran(name, *tests, listed=True, printed="ran\n"):
            log = slice_dir / f"{name}.log"
            log.write_text(printed)
            if listed:
                failed_tests.failed_tests_path(log, PROJECT).write_text(
                    "".join(f"{test}\n" for test in tests))
            return log
        first, again = ran("first", "a", "b"), ran("again", "c")
        bar, red = (kc_said(PROJECT, "FAILED", *said) for said in (
            COVERAGE_BAR, pytest_red(T_SORT)))
        for logs, now, known in (
                ([first, again], ran("n1", "a", "c"), True),
                ([first], ran("n2", "c"), False),
                ([first], ran("n3", "a", "c"), False),
                # a project that lists nothing: nothing tells them apart
                ([ran("bare", listed=False)], ran("n4", listed=False), True),
                ([], ran("n5", "a"), False),
                # by its runner's names, or red on its coverage bar alone,
                # which is no test's
                ([ran("bar", listed=False, printed=bar)],
                 ran("n6", listed=False, printed=bar), True),
                ([ran("bar", listed=False, printed=bar)],
                 ran("n7", listed=False, printed=red), False),
                ([ran("red", listed=False, printed=red)],
                 ran("n8", listed=False, printed=bar), False),
                ([ran("red", listed=False, printed=red)],
                 ran("n9", listed=False, printed=red), True)):
            r.state["noted_reds"] = [{
                "repo": str(repo), "component": PROJECT, "sweep": 1,
                "logs": list(map(str, logs))}]
            assert r._noted_again(repo, PROJECT, now, 0) is known, now
        assert not r._noted_again(Path(tmp) / "Other", PROJECT, first, 0)


def test_origins_mark_is_on_record_before_the_base_moves():
    """Taken before the lease or at a phase's start, rebased or
    fast-forwarded: the full run is owed again, over a stop the moment git is
    done too, and is not where git left the base."""
    if shutil.which("git") is None:
        return
    for own, take in (
            (True, lambda r, repo: r._take_test_origin()),
            (True, lambda r, repo: r._sync_base("2", repo, "main")),
            (False, lambda r, repo: r._sync_base("2", repo, "main"))):
        for stopped in (False, True):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                slice_dir, repo, other = leased_slice(tmp)
                if own:
                    local_commit(repo, "src/local.py")
                tip = pushed(other, "src/one.py", "one = 1\n")
                sh(repo, "fetch", "-q")
                r = origin_loop(slice_dir, repo)
                green_run_over(r, repo)
                attempt = r._git_attempt

                def killed(*args, attempt=attempt, **kw):
                    attempt(*args, **kw)
                    raise KeyboardInterrupt
                if stopped:
                    r._git_attempt = killed
                with contextlib.suppress(KeyboardInterrupt):
                    take(r, repo)
                assert sh(repo, "rev-parse", "main~1" if own else "main") \
                    == tip
                assert load_state(slice_dir)["gate_sweep"]["origin_since"] \
                    == [str(repo)], (own, stopped)
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        green_run_over(r, repo)
        assert r._take_test_origin() is False
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]
        # nor at a phase's start over a file the fast-forward would overwrite
        sh(repo, "reset", "-q", "--hard", "main~1")
        (repo / "docs" / "runbook.md").write_text("restart: uncommitted\n")
        r._sync_base("2", repo, "main")
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]


def test_a_stop_between_the_take_and_its_sweep_is_swept_by_the_resume():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)

        def interrupts():
            raise KeyboardInterrupt

        r = LeasedLoop(slice_dir, leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2],
            repo_root=repo)
        r.in_sweep[2] = interrupts
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        assert load_state(slice_dir)["test_origin"][0]["sweep"] is None

        r2 = LeasedLoop(slice_dir, [(*V["test_clean"], pushes_main)],
                        resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [n for n, *_ in r2.swept] == [3]
        assert load_state(slice_dir)["test_origin"][0]["sweep"] == 3
        assert "before this session the driver" in flat(agent_prompt(r2))


def test_a_findings_re_entry_takes_origin_again_and_is_told_of_that_alone():
    """What moved since is taken in and run before the push of the finding's
    phase, and before the lease that push takes."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        seen = {}

        def fixes(loop):
            (repo / "src" / "fix.py").write_text("fixed = True\n")
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "P2: the fix")

        def moves(loop):
            seen["was"] = sh(repo, "rev-parse", "main")
            pushed(other, "src/two.py", "two = 2\n")

        def second_round(loop):
            seen["head"] = sh(repo, "rev-parse", "main")
            pushes_main(loop)

        script = leased_script(
            lambda: pushed(other, "src/one.py", "one = 1\n"))[:2] + [
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            (*V["exec_done"], fixes), (*V["review_signoff"], moves),
            (*V["test_clean"], second_round)]
        r = LeasedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert seen["head"] != seen["was"]
        rows = load_state(slice_dir)["test_origin"]
        assert [row["round"] for row in rows] == [1, 2]
        assert r.swept[-1] == (3, seen["head"], False), "the lease is free"
        first, second = (flat(agent_prompt(r, n)) for n in (0, 1))
        assert f"at `{rows[0]['origin'][:12]}`" in first
        assert f"at `{rows[1]['origin'][:12]}`" in second
        assert rows[0]["origin"][:12] not in second


def test_a_reattached_test_round_keeps_the_trees_its_session_works_in():
    """A driver that died under a test-agent session: the resume waits for
    that session under the lease, and takes nothing under it. A round that
    never got one is dispatched fresh, under the number it banked, and is
    told."""
    if shutil.which("git") is None:
        return
    for session in ("sess-1", None):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            holder = Path(tmp) / "specs" / "scripts" / "dev-holder"

            def stops(loop, slice_dir=slice_dir, session=session):
                loop.state["in_flight"] = {
                    "phase": None, "role": "test-agent", "round": 1,
                    "verdict_path": str(slice_dir
                                        / "test_phase_result_r1.json"),
                    "session": session, "started_at": "t"}
                loop._save_state()
                raise KeyboardInterrupt

            r = FetchingLoop(slice_dir, [
                (*V["exec_done"], cuts_and_commits({})), V["review_signoff"],
                (*V["test_clean"], stops)], repo_root=repo)
            assert run_to_exit(r) == 130
            pushed(other, "src/one.py", "one = 1\n")
            held = []
            r = FetchingLoop(slice_dir, [
                (*V["test_clean"], lambda loop, held=held, holder=holder,
                 repo=repo: (held.append(holder.exists()), sh(
                     repo, "pull", "-q", "--rebase"),
                     sh(repo, "push", "-q")))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script and held == [True]
            assert [s[4] for s in r.spawned] == [session]
            state = load_state(slice_dir)
            assert state["test_rounds"] == 1
            assert [row["round"] for row in state.get("test_origin") or []] \
                == ([] if session else [1])


def test_the_agent_is_told_nothing_a_hand_has_changed_since():
    """A base left for a conflict, then rebased by hand while the run stood
    stopped: no rebase is owed, and none is said to be."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        was = sh(repo, "rev-parse", "main")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        r.state["gate_sweep"] = {"commits": {str(repo): was}}
        assert not r._take_test_origin()
        assert "the driver left them" in flat(r._test_origin_line(1))
        sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")
        assert r._test_origin_line(1) == ""


# -- the verdict check: every criterion has its verdict before the push -------
#
# Before the push check the driver reads verification.json for a verdict on
# every criterion (`_assert_verdicts`), after the acceptance round that goes on
# to it. One nudge to that session, then the run stops `unverified`.

def test_a_clean_test_round_is_nudged_once_for_its_missing_verdicts_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, PASSED, {},
                       {"owed_after": "../HelmCharts"})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role, **kw):
            nudges.append((prompt, session_id, label, role, kw))
            if "have no verdict" in prompt:   # the session records them
                data = json.loads(r.verification_path.read_text())
                data["items"][2].update(PASSED)
                data["items"][3].update(verdict="owed",
                                        rationale="The offline half is shown.")
                r.verification_path.write_text(json.dumps(data))
            else:                             # and pushes
                r.fake_git.unpushed.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 2
        prompt, session_id, label, role, kw = nudges[0]
        assert (session_id, label, role) == ("sess-test", "[acceptance]",
                                             "test-agent")
        assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
        assert prompt == run_loop.VERDICTS_NUDGE_PROMPT.format(
            verification_path=slice_dir / "verification.json",
            gaps="- V03: no verdict\n- V04: no verdict")
        assert ("This is the one nudge: a criterion still without its verdict "
                "after it stops the run.") in flat(prompt)
        assert "is not on origin" in nudges[1][0], "the push check after it"
        log = (slice_dir / "log.txt").read_text()
        assert ("[acceptance] criteria without a verdict the driver accepts: "
                "V03: no verdict; V04: no verdict") in log
        assert ("[acceptance] every criterion in verification.json has its "
                "verdict (3 pass, 1 owed)") in log


def test_criteria_still_without_a_verdict_stop_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, {},
                       {"verdict": "pass", "rationale": "It works."})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3
        assert len(nudges) == 1 and "have no verdict" in nudges[0]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance left criteria in verification.json without a "
            "verdict the driver accepts after a nudge — V02: no verdict; V03: "
            "`pass` with no evidence. A criterion takes `pass` or `fail` with "
            "a rationale and evidence, or `owed` with `owed_after` and a "
            "rationale. The resume runs acceptance again.")
        log = (slice_dir / "log.txt").read_text()
        assert "unpushed work" not in log, "the push check never ran"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        # The resume runs acceptance again, and its round goes on.
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_test_round_that_appends_a_phase_is_not_checked_and_one_that_appends_none_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        write_criteria(slice_dir, {})
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "broken"},
                   append_phase("2", "Fix the flow")),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings",
                                  "summary": "sub-bar only"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        nudges = []

        def fake_nudge(prompt, *a, **kw):
            nudges.append(prompt)
            records_verdicts(r)

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert not r.script
        assert len(nudges) == 1 and "- V01: no verdict" in nudges[0]
        log = (slice_dir / "log.txt").read_text()
        assert log.index("appended no phase") < log.index(
            "[acceptance] criteria without a verdict")


def failed_round(slice_dir, repo, *then, answer="clean", correct=None):
    """A slice whose acceptance round answers `answer` over V02 ruled `fail`;
    the nudge does `correct(loop, verdict_path)`. Returns (the loop, the nudges
    as (prompt, session, label, role, kw))."""
    write_criteria(slice_dir, PASSED, FAILED,
                   {"owed_after": "../HelmCharts", "verdict": "owed",
                    "rationale": "The offline half is shown."})
    r = ScriptedLoop(slice_dir, [
        V["exec_done"], V["review_signoff"], V["doc_done"],
        ("test-agent", {"outcome": answer, "summary": "18 pass, 1 fail"}),
        *then], repo_root=repo)
    nudges = []

    def fake_nudge(prompt, cwd, session_id, label, role, **kw):
        nudges.append((prompt, session_id, label, role, kw))
        if correct:
            correct(r, slice_dir / "test_phase_result_r1.json")

    r._nudge = fake_nudge
    return r, nudges


def test_a_clean_test_round_over_a_failed_criterion_comes_back_as_findings():
    """AIWF-315, PilotApp slice 094: V04 and V20 were `fail` behind a
    `clean`, and the slice went on. The round's session is told to correct
    one or the other; the phase it appends re-enters the loop as any
    finding's does, spending a generation."""
    commit = {"repo": "/work/Specs", "sha": "a" * 40}

    def append(r, verdict_path):
        append_phase("2", "Count the message sent again")(r)
        verdict_path.write_text(json.dumps({
            "outcome": "findings", "summary": "V02 is short",
            "why": "V02 fails on a message sent again", "commits": [commit]}))

    for answer in ("clean", "findings"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, nudges = failed_round(
                slice_dir, repo, V["exec_done"], V["review_signoff"],
                *VERDICT_TAIL, answer=answer, correct=append)
            assert run_to_exit(r) == 0 and not r.script
            [(prompt, session_id, label, role, kw)] = nudges
            assert (session_id, label, role) == (
                "sess-test", "[acceptance]", "test-agent")
            assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
            assert prompt == run_loop.FAILED_CRITERIA_NUDGE_PROMPT.format(
                verification_path=slice_dir / "verification.json",
                plan_path=slice_dir / "plan.md",
                verdict_path=slice_dir / "test_phase_result_r1.json",
                failed="- V02: A first message sent again is not counted.")
            state = load_state(slice_dir)
            assert state["generation"] == 1 and state["test_rounds"] == 2
            assert state["phases"]["2"]["status"] == "merged"
            assert whys(state)["acceptance-2"] == "V02 fails on a message sent again"
            row = next(h for h in state["history"]
                       if h["role"] == "test-agent")
            assert (row["outcome"], row["summary"],
                    row["failed_criteria"]) == (
                "findings", "V02 is short", ["V02"])
            assert state["base_dispatches"][0]["commits"] == [commit]
            log = (slice_dir / "log.txt").read_text()
            assert ("[acceptance] a clean pass over failed criteria is "
                    "refused: V02") in log
            assert ("[acceptance] the failed criteria come back as P2") in log


def test_a_failed_criterion_whose_verdict_was_wrong_goes_on_as_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo,
                                 correct=lambda r, _: records_verdicts(r))
        assert run_to_exit(r) == 0 and not r.script
        assert len(nudges) == 1
        state = load_state(slice_dir)
        assert state["test_rounds"] == 1 and state["generation"] == 0
        assert ("[acceptance] no criterion is ruled `fail` after the nudge "
                "(3 pass)") in (slice_dir / "log.txt").read_text()


def test_a_criterion_still_failed_after_the_nudge_stops_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 3
        assert len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance handed back a clean pass over criteria without a "
            "passing verdict after a nudge — V02: `fail`, A first message "
            "sent again is not counted. A failed criterion is a finding, "
            "which becomes a phase, or its verdict is wrong; a ruling in the "
            "plan that accepts what it fails on rewords the criterion. The "
            "resume runs acceptance again.")
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert "unpushed work" not in (
            slice_dir / "log.txt").read_text(), "the push check never ran"
        try:       # no session to nudge: no second word to wait for
            r._settle_failed(None, slice_dir / "test_phase_result_r1.json", 1,
                             {}, {"outcome": "clean"})
            raise AssertionError("went on")
        except run_loop.Bailout as e:
            assert "; no session to nudge — V02: `fail`" in e.details
        assert len(nudges) == 1
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_nudge_over_a_failed_criterion_may_answer_with_a_stop_or_a_gap():
    """An `action` or a `blocked` stops the run as a first answer's would; a
    verdict corrected into one the driver does not accept is no way out."""
    def answers(outcome):
        return lambda r, path: path.write_text(json.dumps(
            {"outcome": outcome, "summary": "log in on the dev stage"}))

    def unproven(r, _):
        write_criteria(r.slice_dir, PASSED,
                       dict(FAILED, verdict="owed"), PASSED)

    for correct, code, reason in ((answers("action"), 4, "run_action"),
                                  (answers("blocked"), 3, "blocked"),
                                  (unproven, 3, "unverified")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, _ = failed_round(slice_dir, repo, correct=correct)
            assert run_to_exit(r) == code, reason
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == reason
            if reason == "unverified":
                assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_the_test_phase_is_told_a_criterion_it_fails_becomes_a_phase():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = flat(next(p for role, p in r.prompts
                           if role == "test-agent"))
        assert ("A criterion the slice falls short of clears it in every "
                "generation, whether or not a phase delivered its work: the "
                "driver takes no clean pass over a criterion ruled `fail`."
                ) in prompt


# -- the push check: every repo the slice touched is on its origin ------------
#
# Nothing in the driver pushes a code phase — `_run_phase` ff-merges locally
# in whichever repo the phase targeted — so the push is Acceptance's, per
# its procedure doc. A reviewed-but-unpushed sibling commit never reaches the
# deploy it was meant for (one run's dev roll crash-looped that way), so the
# driver checks once Acceptance is over.

def test_unpushed_sibling_is_nudged_back_to_the_test_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append((session_id, prompt))
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1
        session_id, prompt = nudges[0]
        assert session_id == "sess-test", "the test agent's own session"
        assert str(sib) in prompt and "1 commit(s)" in prompt
        assert "Do not start other work" in prompt
        # the check probed the sibling, not just the invoking repo
        assert any(str(root) == str(sib) and c[0] == "rev-list"
                   for root, c in r.fake_git.calls)


def test_still_unpushed_past_the_cap_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "3"
        nudges = []
        r._nudge = lambda *a, **kw: nudges.append(a)
        assert run_to_exit(r) == 3
        cap = driver_config.PUSH_NUDGE_CAP
        assert len(nudges) == cap
        # each nudge says which it is of the cap, and what follows it
        for n, (prompt, *_) in enumerate(nudges, 1):
            assert (f"This is push nudge {n} of {cap}: work still unpushed "
                    "after the last one stops the run.") in flat(prompt), n
        # and the test agent's own dispatch said so before it reported
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert (f"{flat(run_loop.PUSH_CHECK_LINE.format(cap=cap))}"
                in test_prompt)
        assert ("A repo that does not is nudged back to this session, at "
                f"most {cap} times; still unpushed after the last nudge, the "
                "run stops.") in test_prompt
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and bail["question"] is False
        assert str(sib) in bail["details"] and "3 commit(s)" in bail["details"]
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert not r.fake_git.mutations("push")


def test_a_repo_with_no_origin_branch_at_all_counts_as_unpushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.no_origin.add(str(sib))
        prompts = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            prompts.append(prompt)
            r.fake_git.no_origin.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(prompts) == 1 and "no origin/main at all" in prompts[0]


def test_push_check_skips_the_spec_repo():
    """The spec repo's commits are the slice's own record — the run pushes
    them itself (`_push_spec`) and nothing deploys from them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        specs = specs_phase(slice_dir, tmp)
        r.fake_git.unpushed[str(specs)] = "4"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("the spec repo must not be push-checked"))
        assert run_to_exit(r) == 0
        # never probed against origin (it is still fetched at phase start,
        # like any target repo the driver points an agent at, and the merge
        # still measures the branch against its LOCAL base)
        assert not [c for root, c in r.fake_git.calls
                    if c[0] == "rev-list" and str(root) == str(specs)
                    and any(a.startswith("origin/") for a in c)]


def test_clean_test_phase_checks_the_invoking_repo_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "2"
        r._nudge = lambda *a, **kw: None
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and str(repo) in bail["details"]


# -- the range a phase's merge records ----------------------------------------

def test_merge_records_the_phases_landed_range():
    """The ff-merge is the one moment the phase's own commits are bounded:
    the branch's merge base is the base branch's sha just before the merge,
    the head is the branch tip. Both go on the phase's record — everything
    downstream reads the slice's shipped diff from there, never from the base
    branch since the slice began (which in parallel lanes carries the other
    lanes' merges)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["phases"]["1"]["landed"] == {
            "root": str(repo), "base": "base123", "head": "abc123"}


def merge_base_is_the_branch_once_merged(loop):
    """The fake git answering `merge-base <base> <branch>` as git does once
    the branch is in the base: with the branch's own head."""
    fake = loop.fake_git

    def git(*args, root=None, check=True):
        if args[0] == "merge-base" and fake.mutations("merge"):
            fake.calls.append((root, args))
            return fake.head
        return fake(*args, root=root, check=check)

    loop.git = git


def test_the_landed_base_is_the_merge_base_before_the_merge():
    """The landed record's base is re-taken at the merge (AIWF-104), and
    taken before it: after the merge, the merge base is the branch's head,
    and the range would be empty."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.merge_base = NEW_MB
        merge_base_is_the_branch_once_merged(r)
        assert run_to_exit(r) == 0
        assert r.fake_git.mutations("merge")
        assert load_state(slice_dir)["phases"]["1"]["landed"] == {
            "root": str(repo), "base": NEW_MB, "head": "abc123"}


# -- a base that moved under the branch ---------------------------------------
#
# The merge is `checkout <base>` + `merge --ff-only`, so a parallel session
# that lands on the base between the review and the merge kills the
# fast-forward. Rebasing by hand afterwards puts the record's shas on neither
# branch nor base, which the resume reads as lost work.

def test_a_moved_base_is_rebased_and_the_record_repointed_before_the_merge():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        moved_base(r, "2")
        r.fake_git.merge_base = "mb-before"
        r.fake_git.rebased_merge_base = "mb-after"
        assert run_to_exit(r) == 0
        # the phase's own rebase, before the doc branch's later one
        assert [c for _, c in r.fake_git.mutations("rebase")][0] \
            == ("rebase", "main")
        ps = load_state(slice_dir)["phases"]["1"]
        # the gate's green does not follow the rebase — it is dropped, so
        # the merge stage re-gates the reordered commits
        assert r.gate_calls == [("1", True), ("1", True)]
        assert ps["gate_green_commit"] == "new222"
        # the landed range is measured from the merge base as it is AFTER
        # the rebase, not the one read when the phase started
        assert ps["landed"] == {"root": str(repo), "base": "mb-after",
                                "head": "new222"}
        assert [c for _, c in r.fake_git.mutations("merge")][0] \
            == ("merge", "--ff-only", "phase/074-P1")
        assert "main moved by 2 commit(s) under phase/074-P1" \
            in (slice_dir / "log.txt").read_text()


def test_a_base_that_did_not_move_is_never_rebased():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], V["test_clean"]],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.fake_git.mutations("rebase")
        assert r.gate_calls == [("1", True)]


def test_a_branch_that_will_not_rebase_onto_the_moved_base_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        moved_base(r, "3")
        r.fake_git.fails.add(("rebase", "main"))
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "moved by 3 commit(s)" in bail["details"]
        assert "does not rebase onto it cleanly" in bail["details"]
        assert ("rebase", "--abort") in [c for _, c in r.fake_git.calls]
        assert not r.fake_git.mutations("merge")
        # the request is on the record, for the resume to recognise
        req = load_state(slice_dir)["phases"]["1"]["rebase_requested"]
        assert (req["base"], req["from"]) == ("main", "old111")


def test_a_rebase_that_changes_the_phases_diff_bails():
    """The one thing the rebase must not do is alter what the phase ships:
    proven by diffing the phase's own range before and after."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        moved_base(r, "1")
        r.fake_git.diffs = ["- a\n+ b\n", "- a\n+ c\n"]
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "changed the phase's diff" in bail["details"]
        assert "left rebased on new222" in bail["details"]
        assert not r.fake_git.mutations("merge")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["rebase_requested"]["from"] == "old111"


def test_a_rebase_the_driver_asked_for_is_taken_on_resume():
    """AIWF-7: the driver asked for a rebase and then refused the rebased
    branch as lost work, offering only lossy remedies. Done as asked, the
    merge re-runs the gate over the rewritten commits, and no writer round
    is spent on them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        moved_base(r1, "3")
        r1.fake_git.fails.add(("rebase", "main"))
        assert run_to_exit(r1) == 3
        # The operator rebases by hand: the gated commit is on neither the
        # branch nor the base, and the branch now carries main's tip.
        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P1")
        r2.fake_git.lost.add("abc123")
        r2.fake_git.head = "new333"
        assert run_to_exit(r2) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert "rebase_requested" not in ps
        assert r2.gate_calls == [("1", True)], "the gate re-runs"
        assert ps["gate_green_commit"] == "new333"
        assert [s[0] for s in r2.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert ("branch rebased by hand as the driver asked (old111 → "
                "new333); the gate re-runs") \
            in (slice_dir / "log.txt").read_text()


def rebase_requested_state(**phase):
    state = resume_state(PROJECT, stage="merging")
    state["phases"]["1"].update(gate_green_commit="old111", **phase)
    return state


def test_a_requested_rebase_not_yet_done_asks_again_and_a_reset_branch_is_lost_work():
    ask = {"base": "main", "from": "old111", "ts": "t"}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state(rebase_requested=ask)))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        r.fake_git.not_in.add(("main", "phase/074-P1"))
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "waits on the rebase the driver asked for" in bail["details"]
        assert "Rebase phase/074-P1 onto main" in bail["details"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["rebase_requested"] == ask
        assert ps["gate_green_commit"] == "old111"
        assert not r.gate_calls and not r.fake_git.mutations("merge")

    # Without the request, a branch with no commit of its own over the base
    # is no rewrite of the work but the work gone: lost work, as before.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state()))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "lost_work"
        assert load_state(slice_dir)["phases"]["1"]["gate_green_commit"] \
            == "old111"


def rewritten_branch(tmp, ahead="2"):
    """A loop whose phase 1 has the gate's green `old111` on record, and a
    branch that no longer carries it: rewritten onto `main`, with `ahead`
    commits of its own over it, now at `new333`."""
    slice_dir, repo = make_slice(tmp)
    r = ScriptedLoop(slice_dir, [], repo_root=repo)
    r.state = {"bases": {str(repo): "main"}, "history": [],
               "phases": {"1": {"status": "in_progress", "stage": "executor",
                                "gate_green_commit": "old111"}}}
    r.fake_git.lost.add("old111")
    r.fake_git.ahead["main..phase/074-P1"] = ahead
    r.fake_git.head = "new333"
    return r, repo, slice_dir


def test_a_writers_rewrite_of_the_branch_onto_its_base_is_taken_and_regated():
    """AIWF-295: a writer or a test-fixer that rebased the phase branch onto
    its moved base left the gate's green on neither, and the round bailed
    `lost_work`. Now the record follows the branch: the green is dropped so
    the gate re-runs, and the slice review reads the phase's whole range."""
    with tempfile.TemporaryDirectory() as tmp:
        r, repo, slice_dir = rewritten_branch(tmp)
        ps = r.state["phases"]["1"]
        r._assert_record_still_on("1", ps, repo, "phase/074-P1")
        assert ps["gate_green_commit"] is None
        assert "rebase_requested" not in ps
        assert ("[P1] phase/074-P1 was rewritten onto main under its record "
                "(old111 is not on it, now new333): the gate re-runs, and "
                "the slice review reads the phase's whole range") \
            in (slice_dir / "log.txt").read_text()


def test_a_branch_not_on_its_base_or_with_no_work_of_its_own_is_still_lost():
    """What is taken is a rewrite of the phase's work onto its base. A branch
    that does not carry the base's tip, or a reset that left it no commit of
    its own, is the work gone."""
    for ahead, not_in in (("2", True), ("0", False)):
        with tempfile.TemporaryDirectory() as tmp:
            r, repo, _ = rewritten_branch(tmp, ahead=ahead)
            if not_in:
                r.fake_git.not_in.add(("main", "phase/074-P1"))
            ps = r.state["phases"]["1"]
            try:
                r._assert_record_still_on("1", ps, repo, "phase/074-P1")
            except run_loop.Bailout as bail:
                assert bail.reason == "lost_work", bail.reason
            else:
                raise AssertionError(f"taken: ahead {ahead}, not_in {not_in}")
            assert ps["gate_green_commit"] == "old111"


def test_a_resume_takes_a_branch_rewritten_onto_its_base_without_a_request():
    """A round that rewrote the branch and died before the driver read it
    back is reconciled the same way on the resume: the gate re-runs at the
    merge, and no writer round is spent."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(rebase_requested_state()))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        r.fake_git.lost.add("old111")
        r.fake_git.ahead["main..phase/074-P1"] = "1"
        r.fake_git.head = "new333"
        assert run_to_exit(r) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert r.gate_calls == [("1", True)], "the gate re-runs"
        assert ps["gate_green_commit"] == "new333"
        assert [s[0] for s in r.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert "was rewritten onto main under its record" \
            in (slice_dir / "log.txt").read_text()


def test_doc_phase_prompt_states_diff_files_digest_verbs_and_doc():
    """The doc-writer's dispatch carries the driver's deterministic facts:
    the diff on disk per repo, a section per merged phase (stat, then that
    phase's own diff, over the range the phase landed — never the base
    branch, and never HEAD, which is the doc branch), the whole-plan digest
    with every done-record, the close-out verbs' argument shapes, and the
    branch it works on."""
    def done_record(loop):
        loop.plan_path.write_text(
            loop.plan_path.read_text().rstrip("\n")
            + "\n\n**Done (P1).** Shipped the thing; the flag is `--x`.\n")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "slice.md").write_text("# S\n\nnot the writer's\n")
        script = [(*V["exec_done"], done_record), V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                           "@@ -1 +1 @@\n-x\n+y")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "doc-plan.md" in prompt
        assert "phase/074-docs" in prompt
        assert "Never push" in prompt
        # the diff file: stat on top, then the diff, over P1's landed range
        diff_file = slice_dir / "doc_phase" / "repo.diff"
        text = diff_file.read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n")
        assert text.index(" a.py | 2 +-") < text.index("diff --git a/a.py")
        assert (f"- {repo}: {diff_file} (P1: "
                "1 file changed, 1 insertion(+), 1 deletion(-))") in prompt
        assert [c for _, c in r.fake_git.calls
                if c[:2] == ("diff", "base123..abc123")]
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"
                    and any("main" in a or "HEAD" in a for a in c)]
        # the whole-plan digest, with the done-record and not the intent
        assert "# Orientation digest — the whole slice" in prompt
        assert "**Done (P1).** Shipped the thing" in prompt
        assert "not the writer's" not in prompt
        assert "slice.md is not your input" in prompt
        # the close-out verbs' argument shapes, from the tool's own parser,
        # once each — all in the dispatch line
        assert prompt.count("close_out.py append <close-out.md> --kind {") == 1
        assert "--consequence: what an operator or user experiences" in prompt
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        # where the repo stood before the slice, for a test-fixer's measure
        starts = run_loop.STARTS_LINE.format(
            rows=run_loop.STARTS_ROW.format(root=repo, sha="base123"))
        assert f"- {line}\n{starts}- Work on branch" in prompt
        assert "The other verbs" not in prompt
        assert prompt.count("close_out.py note <close-out.md> <id> --by BY") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert "close_out.py strike <close-out.md> <id> --reason REASON" in prompt
        assert ("--reason: why — resolved/refuted names the commit and the "
                "re-run") in prompt
        # the report is rendered, never written by hand: no Summary, no Focus
        assert "Focus" not in prompt and "Summary" not in prompt


def test_doc_phase_prompt_gives_the_spec_check_over_the_writers_own_files():
    """AIWF-249: the doc-writer edits the spec repo on its base branch in the
    shared tree, beside other runs' files and this run's own record. Its
    dispatch names the spec check over the files it changed, against the
    spec repo's HEAD as the writer found it — recorded in the phase's state
    at the first dispatch, and kept by a resume."""
    tool = plugin_install.TOOLS_DIR / "spec_check.py"

    def command(specs, sha):
        return (f"`python3 {tool} --base {sha} {specs} --paths "
                "<each file you changed there>`")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead1"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert f"A doc edit in the spec repo, {specs}, is checked" in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"

    # A resume into the writer keeps the base the first dispatch recorded,
    # though the spec repo's HEAD moved since.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        state = load_state(slice_dir)
        state["doc_phase"].update(spec_base="spechead1")
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead2"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert "spechead2" not in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"


def test_doc_phase_diff_rows_name_unchanged_repos_without_a_file():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: no changes (P1)" in prompt
        # the folder's own .gitignore, and no diff file
        assert [f.name for f in (slice_dir / "doc_phase").iterdir()] == [
            ".gitignore"]


def test_doc_diffs_are_per_repo_and_hold_the_specs_slices_tree_out():
    """A slice landing in two repos gets a file per repo, each named after
    the phase that landed there — and in the specs repo the `slices/` tree is
    held out, so the driver's own run record and every parallel session's
    stay out of the shipped diff."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Code")
            + "\n" + phase_section("2", "Contract", specs_as_target(tmp)))
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "repo.diff", "specs.diff"]
        assert (out_dir / "repo.diff").read_text().startswith(
            f"{repo} — P1: git diff base123..abc123\n")
        assert (out_dir / "specs.diff").read_text().startswith(
            f"{specs} — P2: git diff base123..abc123\n")
        specs_diffs = [c for root, c in r.fake_git.calls
                       if c[0] == "diff" and str(root) == str(specs)]
        assert specs_diffs, "the specs repo's diff was never read"
        assert all(":(exclude)slices" in c for c in specs_diffs)
        # the exclusion is scoped to the repo that holds the slice folder
        assert all("--" not in c for root, c in r.fake_git.calls
                   if c[0] == "diff" and str(root) == str(repo))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: {out_dir / 'repo.diff'} (P1: " in prompt
        assert f"- {specs}: {out_dir / 'specs.diff'} (P2: " in prompt


def test_doc_diff_file_carries_a_section_per_phase_in_merge_order():
    """Two phases in one repo share a file — a section each, in the order
    they merged, because the ranges are not contiguous once another lane's
    merges sit between them. The row names both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert [f.name for f in out_dir.glob("*.diff")] == ["repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert text.index("— P1: git diff") < text.index("— P2: git diff")
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("(P1: 1 file changed, 1 insertion(+), 1 deletion(-); "
                "P2: 1 file changed, 1 insertion(+), 1 deletion(-))") in prompt


def test_doc_diffs_hold_a_phases_never_print_paths_out():
    """A phase's `Never print:` paths are held out of the doc phase's diff
    file as they are out of the slice review's, and the row says so: until
    0.10.147 the doc-writer alone was handed those files in full."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[(
            "1", "Keys", PROJECT, False,
            "Never print: secrets/ca.yaml, `keys/x.pem`\n")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        assert (slice_dir / "doc_phase" / "repo.diff").exists()
        excludes = (":(exclude)secrets/ca.yaml", ":(exclude)keys/x.pem")
        diffs = [c for root, c in r.fake_git.calls
                 if c[0] == "diff" and "base123..abc123" in c[1:3]
                 and str(root) == str(repo)]
        assert diffs, "the landed range was never diffed"
        assert all(c[-2:] == excludes for c in diffs), diffs
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("held out of it, because plan.md marks them never to print: "
                "`secrets/ca.yaml`, `keys/x.pem`.") in " ".join(prompt.split())


def test_a_merged_phase_without_a_landed_range_is_named_in_the_rows():
    """A phase merged under a plugin before 0.9.16, or in the crash window
    between the ff-merge and the record, has no range to diff — after a
    fast-forward the pre-merge base sha is unrecoverable. The driver says so
    in the dispatch rather than inventing a range."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = {
            "slice": "074_test_slice", "created_at": "t",
            "orchestrator": None, "run_phase": "docs", "tail": 2,
            "bases": {str(repo): "main"}, "known_phases": ["1"],
            "phases": {"1": {"status": "merged", "stage": None,
                             "branch": None, "target": PROJECT,
                             "executor_rounds": 1, "gate_fix_rounds": 0,
                             "review_rounds": 1, "gate_runs": 1,
                             "gate_green_commit": "abc123",
                             "gate_green_log": "x",
                             "reviewed_head": "abc123"}},
            "generation": 0, "test_rounds": 0,
            "in_flight": None, "history": [],
            "wrap_up": NO_WRAP_UP, "doc_phase": doc_run(),
        }
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "- P1: merged with no range on record" in prompt
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"]
        assert not list((slice_dir / "doc_phase").glob("*.diff"))


# -- a phase's commits outside its Target in the doc diff (AIWF-67) -----------
#
# Ansible slice 057's P6 and P7 each corrected a runbook in /work/Ansible, the
# repo P3 landed in, and listed the commit in their `Review:` ledgers beside
# commits in /work/scratch/TerraformState, which no phase targets. Ansible's
# doc diff carried P3's section alone: the corrections were on the doc branch
# and went undocumented.

LEDGER_SUMMARY = "1 file changed, 1 insertion(+), 1 deletion(-)"


def doc_phase_resume(slice_dir, repo, phases):
    """A run resumed at the doc phase's writer with every phase merged and
    stamped — `phases` maps each id to what its record carries beyond that
    (`landed`, the review-set snapshots). The wrap-up is behind it, and
    Acceptance ahead."""
    record = {"status": "merged", "stage": None, "branch": None,
              "target": PROJECT, "executor_rounds": 1, "gate_fix_rounds": 0,
              "review_rounds": 1, "gate_runs": 1,
              "gate_green_commit": "abc123", "gate_green_log": "x",
              "reviewed_head": "abc123"}
    state = {
        "slice": "074_test_slice", "created_at": "t", "orchestrator": None,
        "run_phase": "docs", "tail": 2, "bases": {str(repo): "main"},
        "known_phases": list(phases),
        "phases": {pid: {**record, **extra} for pid, extra in phases.items()},
        "generation": 0, "test_rounds": 0,
        "in_flight": None, "history": [],
        "wrap_up": NO_WRAP_UP, "doc_phase": doc_run(),
    }
    (slice_dir / "state.json").write_text(json.dumps(state))
    for pid in phases:
        stamp_phase(slice_dir / "plan.md", pid, "2026-07-30")


def landed_in(repo, base, head):
    return {"landed": {"root": str(repo), "base": base, "head": head}}


def one_line_diff(name):
    return f"diff --git a/{name} b/{name}\n@@ -1 +1 @@\n-x\n+y"


def test_a_ledgers_commits_join_the_doc_diff_after_the_landed_sections():
    """Slice 057's shape: P1 lands in the repo, and so does P2, whose ledger
    gained a commit there, one in a clone no phase targets, the first again
    under a path inside the repo, and one P1's range already carries. A
    pair the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        tf = Path(tmp) / "scratch" / "TerraformState"
        tf.mkdir(parents=True)
        roles = repo / "roles"
        roles.mkdir()
        (slice_dir / "ledger.md").write_text(ledger(
            ("Old", "/work/scratch/Old", SHA_B2),
            ("Ansible", str(repo), SHA_A),
            ("TerraformState", str(tf), SHA_B),
            ("Ansible", str(roles), SHA_A),
            ("Ansible", str(repo), SHA_C)))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {**landed_in(repo, "abc123", "def456"),
                  "review_set_start": [["/work/scratch/Old", SHA_B2]],
                  "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(roles): str(repo),
                       str(tf): str(tf)}
        g.parents = {SHA_A: "a1" * 20, SHA_B: "b1" * 20, SHA_C: "c1" * 20}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(name)
                   for name in ("p1.py", "p2.py", "runbook.md", "main.tf")]
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "TerraformState.diff", "repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123",
            f"{repo} — P2: git diff abc123..def456",
            f"{repo} — P2, ledger ledger.md: git diff a1a1a1a1a1a1.."
            f"{SHA_A[:12]}"]
        assert text.endswith(f"{SHA_A[:12]}\n\n{g.stat}\n\n"
                             + one_line_diff("runbook.md") + "\n")
        assert (out_dir / "TerraformState.diff").read_text() == (
            f"{tf} — P2, ledger ledger.md: git diff b1b1b1b1b1b1.."
            f"{SHA_B[:12]}\n\n{g.stat}\n\n" + one_line_diff("main.tf") + "\n")
        # the pair from before P2 and the commit P1's range carries are
        # diffed nowhere
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            SHA_B2 in a or SHA_C in a for a in c)]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {out_dir / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY}; P2 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n"
                f"- {tf}: {out_dir / 'TerraformState.diff'} (P2 ledger "
                f"{SHA_B[:12]}: {LEDGER_SUMMARY}) — no phase's Target: "
                "nothing pushes a doc edit there, so a doc this needs goes in "
                "the close-out report\n- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt


def test_ledger_lines_the_driver_cannot_diff_are_named_and_in_no_file():
    """A gained line naming a path that is no checkout (missing, or a plain
    directory), a commit its clone does not have, a root commit, or more
    than one commit is a row of its own after the phases' rows — P2 merged
    with no range on record, and its ledger is read all the same. A line
    naming two commits the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        gone, plain = Path(tmp) / "gone", Path(tmp) / "plain"
        plain.mkdir()
        (slice_dir / "ledger.md").write_text(
            ledger(("Gone", str(gone), SHA_A), ("Plain", str(plain), SHA_A),
                   ("Ansible", str(repo), SHA_B),
                   ("Ansible", str(repo), SHA_C))
            + bump_row(str(repo), SHA_B2, SHA_A)
            + bump_row("/work/scratch/Old", SHA_B, SHA_B2))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {"review_set_start": [], "review_set_ambiguous_start": [
                ["/work/scratch/Old", [SHA_B, SHA_B2]]]}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(plain): ""}
        g.parents = {SHA_A: "a1" * 20}   # SHA_C has none: a root commit
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        tail = "so its changes are not in the files above"
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n"
                "- P2: merged with no range on record (an earlier plugin "
                "version, a resume past a crash at its merge, or its commits "
                "rewritten by hand) — its changes are not in the files "
                "above\n"
                f"- P2: {gone} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {plain} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_B} in ledger.md — no such commit there, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_C} in ledger.md — a root commit, with no "
                f"parent to diff against, {tail}\n"
                f"- P2: ledger.md names more than one commit for {repo} on one "
                f"line ({SHA_B2}, {SHA_A}) — the driver cannot tell which is "
                "the phase's, so none of them is in the files above\n"
                "- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.count(f"{repo} — ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_A, SHA_B, SHA_C, SHA_B2))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: P2 ledger ledger.md: {gone} {SHA_A} — not a git "
                "checkout; its changes are not in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md: {repo} {SHA_C} — a root "
                "commit, with no parent to diff against; its changes are not "
                "in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md names more than one commit "
                f"for {repo} on one line ({SHA_B2}, {SHA_A}); none of them is "
                "in the diff files\n") in log


def test_a_ledger_section_is_redacted_over_its_commit_and_parent():
    """The redactor reads a ledger section's blobs at the commit's parent and
    at the commit itself. P1's own range came out empty, and the repo still
    gets a file for its ledger commit, and no `no changes` row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Rotate", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("Ansible", str(repo), SHA_A)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        parent = "a1" * 20
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: parent}
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
        g.stats = {"base123..abc123": ""}
        g.stat = f" {SECRET_PATH} | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = diff
        g.blobs = {(parent, SECRET_PATH): old, (SHA_A, SECRET_PATH): new}
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        text = path.read_text()
        assert text.startswith(
            f"{repo} — P1, ledger ledger.md: git diff {parent[:12]}.."
            f"{SHA_A[:12]}\n\n {SECRET_PATH} | 2 +-\n")
        assert text.splitlines()[-3:] == [
            "-[Secret ca-key: 1 data line]", "+[Secret ca-key: 1 data line]",
            " [Secret ca-key: 1 data line]"]
        shows = [c for _, c in g.calls if c[0] == "show"]
        assert ("show", f"{parent}:{SECRET_PATH}") in shows
        assert ("show", f"{SHA_A}:{SECRET_PATH}") in shows
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert f"- {repo}: no changes" not in prompt
        assert (f"doc phase: 3 Secret data line(s) stubbed in {path}"
                in (slice_dir / "log.txt").read_text())


# -- the slice's own commits after its phases in the doc diff (AIWF-260/285) --
#
# PilotApp slice 066: a session at the tail committed a schema, docstring and
# OpenAPI reword straight on main. No phase's range and no ledger carried it,
# so the doc diff had no section for it and the doc-writer found it by
# `git log` (AIWF-260). The section that closes each file now credits a
# commit by the sha its maker reported, never by a range over the base
# (AIWF-285): in slice 072 other Pilot sessions committed to the shared spec
# tree inside the ranges of the run's own rounds, and in slice 069 the test
# round's rebase rewrote main under its own range.

SHA_D = "d4" + "5e" * 19
SHA_OTHER = "0e" * 20
OWN = run_loop.OWN_COMMITS_HEADER


def with_state(slice_dir, **extra):
    """The resumed state `doc_phase_resume` wrote, with `extra` over it."""
    state = load_state(slice_dir)
    state.update(extra)
    (slice_dir / "state.json").write_text(json.dumps(state))


def own_commits(repo, *blocks):
    """The section closing a doc diff file, a block per (sha, who, stat,
    diff) — each sha's parent its first two hex digits repeated."""
    return f"{repo} — {OWN}\n\n" + "\n".join(
        f"commit {sha[:12]}, made by {who}: git diff {sha[:2] * 6}.."
        f"{sha[:12]}\n\n{stat}\n\n{diff}\n" for sha, who, stat, diff in blocks)


def test_only_the_commits_each_round_reported_are_credited_on_a_shared_base():
    """Slice 072's shape: another session commits on main while the full
    run's test-fixer works, and again while the acceptance round does. The
    fixer reports its commit in the repo, the acceptance round one there and
    one in the spec repo, and those are all the closing sections hold, the
    fixer's in the doc phase's first run and the acceptance round's in the one
    that follows its phase: what the other session put on main is in no
    section, and no range over the base is read for it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = str(loop_git.spec_root_for(slice_dir))

        def another_session(head):
            def effect(loop):
                loop.fake_git.head = head
                loop.sweep_reds.clear()
            return effect

        def appends(loop):
            another_session(SHA_C)(loop)
            append_phase("2", "The gap")(loop)

        tested = [*reported(specs, SHA_B2), *reported(repo, SHA_B)]
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "reworded",
                                  "commits": reported(repo, SHA_A)},
                   another_session(SHA_OTHER)), V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "a gap",
                                  "commits": tested}, appends),
                  V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("x.py")
        assert run_to_exit(r) == 0 and not r.script
        assert [(rec["role"], rec["round"], rec.get("commits"))
                for rec in load_state(slice_dir)["base_dispatches"]] == [
            ("test-fixer", 1, reported(repo, SHA_A)),
            ("test-agent", 1, tested), ("test-agent", 2, None)]
        first, second = slice_dir / "doc_phase", slice_dir / "doc_phase/r2"
        for out_dir, own in (
                (first, (SHA_A, "the test-fixer on a full test run's red (r1)")),
                (second, (SHA_B, "the test agent (acceptance r1)"))):
            text = (out_dir / "repo.diff").read_text()
            assert [line for line in text.splitlines()
                    if line.startswith(f"{repo} — ")][1:] == [
                f"{repo} — {OWN}"]
            assert text.endswith(own_commits(repo, (*own, g.stat, g.diff)))
            assert text.count(", made by ") == 1
        assert not (first / "specs.diff").exists()
        assert (second / "specs.diff").read_text() == own_commits(
            specs, (SHA_B2, "the test agent (acceptance r1)", g.stat, g.diff))
        # the other session's commits are in no file, and no range over the
        # base was listed
        for path in first.rglob("*.diff"):
            for sha in (SHA_OTHER, SHA_C):
                assert f"commit {sha[:12]}" not in path.read_text()
        assert not [c for _, c in g.calls if c[0] == "rev-list"
                    and "--first-parent" in c]
        prompts = [p for role, p in r.prompts if role == "doc-writer"]
        assert (f"- {repo}: {first / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                "- The plan is") in prompts[0]
        assert (f"- {repo}: {second / 'repo.diff'} (P2: {LEDGER_SUMMARY}; "
                f"acceptance r1 {SHA_B[:12]}: {LEDGER_SUMMARY})\n"
                f"- {specs}: {second / 'specs.diff'} (acceptance r1 "
                f"{SHA_B2[:12]}: {LEDGER_SUMMARY})\n- The plan is") \
            in prompts[1]
        assert ("this run is for P2, merged since. The files below carry that "
                "work, and the slice's own commits since the docs were last "
                "written.") in flat(prompts[1])


def test_a_rebase_and_its_fixes_the_test_round_reported_close_the_file():
    """Slice 069's shape: the test round rebased main onto origin,
    rewriting the phases' and the test-fixer's commits, then committed
    the renumbering of the slice's migrations and two test fixes, and the
    round reported all three. They close the file after P1 — and so does
    the fixer's commit from before the rebase, which main no longer
    carries: a reported commit is held to no branch's history."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Migrations", PROJECT,
                                                   True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B, SHA_C, SHA_B2)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.head = "rebased1"   # main as the rebase left it, carrying none
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "fixer.py", "renumber.py", "fix1.py", "fix2.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123", f"{repo} — {OWN}"]
        tested = "the test agent (acceptance r1)"
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", g.stat,
             one_line_diff("fixer.py")),
            (SHA_B, tested, g.stat, one_line_diff("renumber.py")),
            (SHA_C, tested, g.stat, one_line_diff("fix1.py")),
            (SHA_B2, tested, g.stat, one_line_diff("fix2.py"))))
        log = (slice_dir / "log.txt").read_text()
        assert "rewritten" not in log and "not in the diff files" not in log


def test_the_slices_own_commits_are_one_section_closing_the_file():
    """After P1's landing and its ledger commit, one section closes the
    file: a block per reported commit in dispatch order, the full runs'
    test-fixers and the acceptance rounds as they came, and the dispatch row a
    summary per commit. A round that left no commit adds nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": role, "round": n, "commits": reported(repo, *shas)}
            for role, n, shas in (
                ("test-fixer", 1, (SHA_A,)), ("test-fixer", 2, ()),
                ("test-agent", 1, (SHA_B,)), ("test-fixer", 3, (SHA_B2,)),
                ("test-agent", 2, (SHA_C,)))])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2,
                                                   SHA_C, SHA_D)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "ledger.py", "fixer.py", "tested.py", "again.py",
                 "late.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        assert path.read_text() == "\n".join([
            f"{repo} — P1: git diff base123..abc123\n\n{stat}\n\n"
            + one_line_diff("p1.py") + "\n",
            f"{repo} — P1, ledger ledger.md: git diff {'d4' * 6}.."
            f"{SHA_D[:12]}\n\n{stat}\n\n" + one_line_diff("ledger.py") + "\n",
            own_commits(
                repo,
                (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
                 one_line_diff("fixer.py")),
                (SHA_B, "the test agent (acceptance r1)", stat,
                 one_line_diff("tested.py")),
                (SHA_B2, "the test-fixer on a full test run's red (r3)", stat,
                 one_line_diff("again.py")),
                (SHA_C, "the test agent (acceptance r2)", stat,
                 one_line_diff("late.py")))])
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; P1 ledger "
                f"{SHA_D[:12]}: {LEDGER_SUMMARY}; test-fixer r1 {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r1 {SHA_B[:12]}: "
                f"{LEDGER_SUMMARY}; test-fixer r3 {SHA_B2[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r2 {SHA_C[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert ("and, closing the file, a section for the slice's own commits "
                "after its phases: each commit the full test run's test-fixer, "
                "the wrap-up or a test-agent round made") in flat(prompt)


def test_a_reported_commit_a_phase_or_the_ledger_carries_is_not_repeated():
    """A reported commit P1's range carries, one the ledger lists, and one
    an earlier entry already named have their sections already: each is in
    the file once."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_C, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_D, SHA_A, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_D)}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith("commit ")] == [
            f"commit {SHA_A[:12]}, made by the test-fixer on a full test run's "
            f"red (r1): git diff {'96' * 6}..{SHA_A[:12]}",
            f"commit {SHA_B[:12]}, made by the test agent (acceptance r1): "
            f"git diff {'4e' * 6}..{SHA_B[:12]}"]
        diffs = [c for _, c in g.calls if c[0] == "diff"]
        assert not [c for c in diffs if any(SHA_C in a for a in c)]
        # the ledger's section and the first entry's block, a stat and a
        # diff each
        for sha in (SHA_D, SHA_A):
            read = [c for c in diffs
                    if any(a.endswith(f"..{sha}") for a in c)]
            assert [c[1].startswith("--stat") for c in read][:2] == [
                True, False]
            # the run's last look at what no review read takes the stat alone
            assert all(c[1].startswith("--stat") for c in read[2:])


def test_reported_commits_the_driver_cannot_credit_are_rows_and_no_section():
    """A merge commit, a sha the repo lacks, a root commit, a path that is
    no checkout and entries that name no repo and sha are a row each, after
    the repo's; so is a round whose verdict reported no list, and one with
    no `commits` on record — an older plugin's {before, after} record. The
    one readable commit closes the file."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        gone = Path(tmp) / "gone"
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        unreadable = [{"repo": str(repo)}, {"repo": str(repo), "sha": "HEAD"},
                      "abc"]
        with_state(slice_dir, base_dispatches=[
            {"role": "test-agent", "round": 1,
             "commits": [*reported(repo, SHA_B2, SHA_B, SHA_C),
                         *reported(gone, SHA_A), *unreadable,
                         *reported(repo, SHA_A)]},
            {"role": "test-fixer", "round": 1, "commits": None},
            {"role": "test-agent", "round": 2, "before": {str(repo): "0" * 40},
             "after": {str(repo): "1" * 40}}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: "96" * 20, SHA_B2: "25" * 20}   # SHA_C: a root
        g.merges.add(SHA_B2)
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        tail = "so its changes are not in the files above"
        lost = "any commit it made is not in the files above"
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; acceptance r1 "
                f"{SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                f"- acceptance r1: {repo} {SHA_B2} — a merge commit, whose diff "
                f"would carry the branch it brought in, {tail}\n"
                f"- acceptance r1: {repo} {SHA_B} — no such commit there, {tail}\n"
                f"- acceptance r1: {repo} {SHA_C} — a root commit, with no parent "
                f"to diff against, {tail}\n"
                f"- acceptance r1: {gone} {SHA_A} — not a git checkout, {tail}\n"
                + "".join(f"- acceptance r1: {json.dumps(entry)} — unreadable: not "
                          f"a repo's path and a commit's sha, {tail}\n"
                          for entry in unreadable)
                + f"- test-fixer r1: its verdict reported no `commits` list — "
                f"{lost}\n"
                "- acceptance r2: no commits on record (the round handed back "
                "no verdict, or an earlier plugin version recorded it) — "
                f"{lost}\n- The plan is") in prompt
        text = path.read_text()
        assert text.endswith(own_commits(
            repo, (SHA_A, "the test agent (acceptance r1)", g.stat,
                   g.diff)))
        assert text.count("commit ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_B, SHA_B2, SHA_C))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: acceptance r1: {repo} {SHA_B2} — a merge commit, "
                "whose diff would carry the branch it brought in; its changes "
                "are not in the diff files\n") in log
        assert ("doc phase: acceptance r2 has no commits on record — any "
                "commit it made is not in the diff files\n") in log
        assert ("doc phase: test-fixer r1's verdict reported no `commits` "
                "list — any commit it made is not in the diff files\n") in log


def test_a_reported_commit_only_to_slices_gets_no_section_and_no_row():
    """In the spec repo the `slices/` tree is held out of a reported
    commit's diff too: one that touched only the run's record comes out
    empty, and a repo whose reported commits all did gets no file and no
    row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir,
                   bases={str(repo): "main", str(specs): "main"},
                   base_dispatches=[{"role": "test-agent", "round": 1,
                                     "commits": reported(specs, SHA_A)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.parents = {SHA_A: "a1" * 20}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.stats = {f"{'a1' * 20}..{SHA_A}": ""}
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        assert ("diff", "--stat=100", f"{'a1' * 20}..{SHA_A}", "--", ".",
                ":(exclude)slices") in [c for _, c in g.calls]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {specs}" not in prompt and "test phase r1" not in prompt
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt


def base_dispatch_slice(tmp):
    """A slice whose one phase lands in a sibling the test agent must push,
    the run's dispatch records read as each session sees them on disk."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    seen = []

    def moves(head):
        def effect(loop):
            seen.append(copy.deepcopy(
                load_state(slice_dir).get("base_dispatches")))
            loop.fake_git.head = head
        return effect
    return slice_dir, repo, sib, seen, moves


def test_a_base_dispatch_is_on_disk_before_its_session_with_no_commits():
    """An acceptance round's record is written before the session with no
    `commits`, and takes the commits its verdict reported — again from its
    verdict file once the push check's nudge is over, which the nudge told the
    session to add its own commit to."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)
        first = reported(repo, SHA_A)
        tested = reported(sib, SHA_B)
        rebased = [*tested, *reported(sib, SHA_C)]
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "-",
                                  "commits": first},
                   lambda loop: (moves("tested1")(loop),
                                 append_phase("2", "More")(loop))),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "clean", "summary": "-",
                                  "commits": tested}, moves("tested2"))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        verdict_path = slice_dir / "test_phase_result_r2.json"
        nudges = []

        def nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            verdict_path.write_text(json.dumps(
                {"outcome": "clean", "summary": "-", "commits": rebased}))
            r.fake_git.unpushed.clear()

        r._nudge = nudge
        assert run_to_exit(r) == 0
        one = {"role": "test-agent", "round": 1}
        assert seen[0] == [one]
        one["commits"] = first
        assert seen[1] == [one, {"role": "test-agent", "round": 2}]
        assert load_state(slice_dir)["base_dispatches"] == [
            one, {"role": "test-agent", "round": 2, "commits": rebased}]
        [prompt] = nudges
        assert ("Do not start other work. A commit this makes — a rebase's, a "
                "fix's — goes into `commits` in your verdict file, "
                f"{verdict_path}, as well.") in flat(prompt)


def test_a_base_dispatch_takes_a_bails_commits_and_none_at_an_interrupt():
    """A bail is the round's end: the commits its verdict reported are on
    record. An interrupt hands back no verdict, so an acceptance round the
    driver was stopped in before it heard a session keeps no `commits`, and the
    resume's round is a record of its own."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)

        def stopped(loop):
            moves("tested1")(loop)
            raise KeyboardInterrupt

        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  (*V["test_clean"], stopped)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 130
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1}]

        blocked = ("test-agent", {"outcome": "blocked", "summary": "stuck",
                                  "commits": reported(sib, SHA_B)},
                   moves("tested2"))
        r = ScriptedLoop(slice_dir, [blocked], resume=True, repo_root=repo)
        r.fake_git.head = "tested1"
        assert run_to_exit(r) == 3
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1},
            {"role": "test-agent", "round": 2,
             "commits": reported(sib, SHA_B)}]


def test_a_reattached_test_round_keeps_one_record_and_takes_its_commits():
    """The interrupted acceptance round's record was written before its
    session: the reattach finds it by role and round, and it takes the commits
    the verdict the reattached session wrote reports."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance", test_rounds=1, base_dispatches=[
            {"role": "test-agent", "round": 1}], **green_sweep(repo))
        state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(slice_dir / "test_phase_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir,
                         [("test-agent", {"outcome": "clean", "summary": "ok",
                                          "commits": reported(repo, SHA_A)},
                           fixer_commits("tested1"))],
                         resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert ("test-agent", "sess-crashed",
                driver_config.TIMEOUTS["test-agent"]) in r.session_resumes
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_A)}]


# -- the run's own commits in the slice review's diff --------------------------
#
# No phase's range carries what an acceptance round or a sweep's test-fixer
# commits on a base branch, and the slice review read the phases' ranges alone.
# The fixer's on a sweep's red comes before the first review and changes what a
# test asserts. A review's files now close as the doc phase's do, with those of
# these commits no earlier review was handed.

OWN_LINE = flat(run_loop.REVIEW_OWN_COMMITS)
UNREAD = "no slice review read these commits"


def rounds_commit(loop, *shas):
    """The fake git of a run whose rounds report `shas` in its repo: each a
    commit with a parent, and every diff the one line."""
    g = loop.fake_git
    g.toplevels[str(loop.repo_root)] = str(loop.repo_root)
    g.parents.update({sha: sha[:2] * 20 for sha in shas})
    g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
    g.diff = one_line_diff("a.py")


def agent_round(outcome, commits, *effect):
    """An acceptance round that reports `commits`."""
    return ("test-agent", {"outcome": outcome, "summary": "one gap",
                           "commits": commits}, *effect)


def review_diff(slice_dir, n, name="repo"):
    return (slice_dir / "review" / f"diff_r{n}" / f"{name}.diff").read_text()


def handed(slice_dir):
    """The run's own commits on the review's record: (review, repo, sha)."""
    return [(rec["review"], rec["repo"], rec["sha"])
            for rec in load_state(slice_dir)["review"].get("own_commits", [])]


def unread_lines(slice_dir):
    return [line.partition("] ")[2] for line in
            (slice_dir / "log.txt").read_text().splitlines()
            if UNREAD in line]


def test_the_first_review_reads_what_the_sweeps_fixer_committed():
    """The fixer's commit on the first sweep's red is on the base before any
    review: the first review's file closes with it as the doc phase's does,
    its row and one sentence name it, and the record says it was handed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(SHA_A), V["review_signoff"],
                  *TAIL], suites=SWEEP_RED,
            setup=lambda loop: rounds_commit(loop, SHA_A))
        assert code == 0 and not r.script
        repo, g = r.repo_root, r.fake_git
        text = review_diff(slice_dir, 1)
        closing = own_commits(repo, (
            SHA_A, "the test-fixer on a full test run's red (r1)", g.stat, g.diff))
        assert text == (f"{repo} — P1: git diff base123..abc123\n\n{g.stat}"
                        f"\n\n{g.diff}\n\n{closing}")
        assert (slice_dir / "doc_phase" / "repo.diff").read_text() == text
        [prompt] = reviews_of(r)
        path = slice_dir / "review" / "diff_r1" / "repo.diff"
        assert (f"\n\n- {repo}: {path} (P1: {LEDGER_SUMMARY}; test-fixer r1 "
                f"{SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                f"{run_loop.REVIEW_OWN_COMMITS}\n"
                "Read the diff from those files") in prompt
        assert "\n\n\n" not in prompt
        assert handed(slice_dir) == [(1, str(repo), SHA_A)]
        assert unread_lines(slice_dir) == []


def test_a_later_review_is_handed_only_the_commits_no_earlier_one_was():
    """A review of fix phases gets none of what the first one had, and one
    of a phase the acceptance round appended gets that round's commit alone.
    The commits after the last review start no review: one line names them once
    Acceptance is over. The doc phase's runs are handed them likewise,
    each round's once."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(SHA_A), V["review_issues"],
                  V["exec_done"], V["review_signoff"], V["doc_done"],
                  agent_round("findings", reported(repo, SHA_B),
                              append_phase("3", "More")),
                  V["exec_done"], V["review_signoff"], V["doc_done"],
                  agent_round("clean", reported(repo, SHA_C, SHA_D))],
            suites=SWEEP_RED,
            setup=lambda loop: rounds_commit(loop, SHA_A, SHA_B, SHA_C,
                                             SHA_D))
        assert code == 0 and not r.script
        texts = [review_diff(slice_dir, n) for n in (1, 2, 3)]
        assert [[sha for sha in (SHA_A, SHA_B, SHA_C, SHA_D)
                 if f"commit {sha[:12]}, made by" in text]
                for text in texts] == [[SHA_A], [], [SHA_B]]
        assert [OWN in text for text in texts] == [True, False, True]
        assert [OWN_LINE in flat(prompt) for prompt in reviews_of(r)] == [
            True, False, True]
        assert handed(slice_dir) == [(1, str(repo), SHA_A),
                                     (3, str(repo), SHA_B)]
        assert unread_lines(slice_dir) == [
            f"{UNREAD} the run made after the phases it reviewed: acceptance "
            f"r2: {repo} {SHA_C}; acceptance r2: {repo} {SHA_D}"]
        docs = slice_dir / "doc_phase"
        assert [[sha for sha in (SHA_A, SHA_B, SHA_C, SHA_D)
                 if f"commit {sha[:12]}, made by" in path.read_text()]
                for path in (docs / "repo.diff", docs / "r2" / "repo.diff")] \
            == [[SHA_A], [SHA_B]]


def test_a_review_dispatched_again_is_handed_the_same_commits():
    """A review that answered `blocked`, and one its run was killed in, are
    dispatched again under their number by the resume, with the commits the
    first dispatch was handed — on record once."""
    def killed(loop):
        raise KeyboardInterrupt

    for step, code in (
            (("code-reviewer", {"outcome": "blocked", "summary": "stuck"}), 3),
            ((*V["review_signoff"], killed), 130)):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()):
                slice_dir, r, stopped = selecting_run(
                    tmp, [V["exec_done"], sweep_fix(SHA_A), step],
                    suites=SWEEP_RED,
                    setup=lambda loop: rounds_commit(loop, SHA_A))
            assert stopped == code
            repo, first = r.repo_root, review_diff(slice_dir, 1)
            assert f"commit {SHA_A[:12]}, made by" in first
            assert handed(slice_dir) == [(1, str(repo), SHA_A)]
            shutil.rmtree(slice_dir / "review" / "diff_r1")
            r = SelectingLoop(slice_dir, [V["review_signoff"], *TAIL],
                              repo_root=repo, resume=True)
            rounds_commit(r, SHA_A)
            r.fake_git.head = "fixer1"
            with tree_is(TREE):
                assert run_to_exit(r) == 0 and not r.script
            assert review_diff(slice_dir, 1) == first
            [prompt] = reviews_of(r)
            assert f"; test-fixer r1 {SHA_A[:12]}: " in prompt
            assert OWN_LINE in flat(prompt)
            assert handed(slice_dir) == [(1, str(repo), SHA_A)]
            assert unread_lines(slice_dir) == []


def test_a_repo_with_the_rounds_commits_alone_gets_a_file_and_a_lost_one_a_row():
    """An acceptance round commits in the spec repo, which no phase targets:
    its file holds the closing section alone, `slices/` held out. A commit the
    repo lacks, a path that is no checkout and an entry that names no commit
    are a row each, logged under the review; the two that name one are handed
    with their row and not named to the next review."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs, gone = (Path(tmp) / "specs").resolve(), Path(tmp) / "gone"
        lost = [*reported(repo, SHA_B), *reported(gone, SHA_C)]
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", [*lost, "abc", *reported(specs, SHA_A)],
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", [], append_phase("3", "Third")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        g = r.fake_git
        rounds_commit(r, SHA_A)
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        assert run_to_exit(r) == 0 and not r.script
        out = slice_dir / "review" / "diff_r2"
        assert sorted(f.name for f in out.glob("*.diff")) == [
            "repo.diff", "specs.diff"]
        assert review_diff(slice_dir, 2, "specs") == own_commits(specs, (
            SHA_A, "the test agent (acceptance r1)", g.stat, g.diff))
        assert ("diff", f"{'96' * 20}..{SHA_A}", "--", ".",
                ":(exclude)slices") in [c for _, c in g.calls]
        first, second, third = reviews_of(r)
        tail = "so its changes are not in the files above\n"
        assert (f"- {repo}: {out / 'repo.diff'} (P2: {LEDGER_SUMMARY})\n"
                f"- {specs}: {out / 'specs.diff'} (acceptance r1 {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n"
                f"- acceptance r1: {repo} {SHA_B} — no such commit there, {tail}"
                f"- acceptance r1: {gone} {SHA_C} — not a git checkout, {tail}"
                "- acceptance r1: \"abc\" — unreadable: not a repo's path and a "
                f"commit's sha, {tail}{run_loop.REVIEW_OWN_COMMITS}") in second
        for sha in (SHA_A, SHA_B, SHA_C):
            assert sha[:12] not in first and sha[:12] not in third
        assert handed(slice_dir) == [
            (2, str(repo), SHA_B), (2, str(gone), SHA_C),
            (2, str(specs), SHA_A)]
        log = (slice_dir / "log.txt").read_text()
        assert (f"slice review 2: acceptance r1: {gone} {SHA_C} — not a git "
                "checkout; its changes are not in the diff files\n") in log
        assert unread_lines(slice_dir) == []


def test_a_landed_phases_never_print_paths_are_out_of_the_closing_section():
    """P1's `Never print:` line, reviewed before the acceptance round
    committed, holds its paths out of that commit's block, and the second
    review's dispatch names them; P2's own section is as it was."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Keys", PROJECT, False, "Never print: keys/x.pem\n")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(repo, SHA_A),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        rounds_commit(r, SHA_A)
        assert run_to_exit(r) == 0 and not r.script
        first, second = reviews_of(r)
        for prompt in (first, second):
            assert ("which plan.md marks never to print, held out of it: "
                    "`keys/x.pem`.") in flat(prompt)
            assert "with `-- . ':(exclude)keys/x.pem'` in place" \
                in flat(prompt)
        calls = [c for _, c in r.fake_git.calls if c[0] == "diff"]
        mine = [c for c in calls if f"{'96' * 20}..{SHA_A}" in c]
        # a stat and a diff for the review, and for the doc phase
        assert len(mine) == 4
        assert all(c[-3:] == ("--", ".", ":(exclude)keys/x.pem") for c in mine)
        assert ("diff", "base123..abc123") in calls


def test_the_rounds_commits_reach_the_reviewer_redacted_or_not_at_all():
    """A Secret's data in an acceptance round's commit is stubbed over the
    commit and its parent. One the redactor cannot redact stops the run before
    the reviewer, the repo's file unwritten and nothing on record as handed."""
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    changed, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
    parent = "96" * 20
    for diff, blobs in (
            (changed, {(parent, SECRET_PATH): old, (SHA_A, SECRET_PATH): new}),
            (secret_removal(flow), {(parent, SECRET_PATH): flow})):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], V["doc_done"],
                agent_round("findings", reported(repo, SHA_A),
                            append_phase("2", "Second")),
                V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
            rounds_commit(r, SHA_A)
            # P1 to its review and to the docs; P2 and the acceptance round's
            # commit to the review of theirs
            r.fake_git.diffs = [*[one_line_diff("a.py")] * 3, diff]
            r.fake_git.blobs = blobs
            code = run_to_exit(r)
            assert_no_secret_on_disk(slice_dir)
            log = (slice_dir / "log.txt").read_text()
            if diff is changed:
                assert code == 0
                assert review_diff(slice_dir, 2).splitlines()[-3:] == [
                    "-[Secret ca-key: 1 data line]",
                    "+[Secret ca-key: 1 data line]",
                    " [Secret ca-key: 1 data line]"]
                assert (f"slice review 2: the slice's own commits in {repo} — "
                        "3 Secret data line(s) stubbed\n") in log
                continue
            assert code == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("redaction", None)
            assert f"in {parent}..{SHA_A} of {repo}; the driver" \
                in bail["details"]
            assert len(reviews_of(r)) == 1
            assert not (slice_dir / "review" / "diff_r2" / "repo.diff").exists()
            assert handed(slice_dir) == []


def test_a_review_leaves_a_commit_it_reads_elsewhere_to_that_section():
    """A commit P1's range carries was read with P1, and one P1's ledger
    lists is in its ledger section: neither gets a block, a sentence or a
    line at the run's end, and the ledger's is on record."""
    with tempfile.TemporaryDirectory() as tmp:
        listed = Path(tmp) / "specs/slices/074_test_slice/ledger.md"
        slice_dir, repo = review_set_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            (*V["exec_done"], writes(listed, ledger(("App", str(repo),
                                                     SHA_A)))),
            V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(repo, SHA_C),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        g = r.fake_git
        rounds_commit(r, SHA_A, SHA_C)
        dispatch = r._dispatch_review

        def as_dispatched(rv, n, *args):
            if n == 1:      # a round reported what P1's ledger lists
                r.state["base_dispatches"] = [
                    {"role": "test-fixer", "round": 1, "as": "clean",
                     "commits": reported(repo, SHA_A)}]
            else:           # P2 landed on P1's head
                r.state["phases"]["2"]["landed"].update(base="abc123",
                                                        head="def456")
            return dispatch(rv, n, *args)

        r._dispatch_review = as_dispatched
        # P1's range alone carries SHA_C
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        assert run_to_exit(r) == 0 and not r.script
        text = review_diff(slice_dir, 1)
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123",
            f"{repo} — P1, ledger ledger.md: git diff {'96' * 6}.."
            f"{SHA_A[:12]}"]
        assert OWN not in review_diff(slice_dir, 2)
        assert not [p for p in reviews_of(r) if OWN_LINE in flat(p)]
        assert handed(slice_dir) == [(1, str(repo), SHA_A)]
        assert unread_lines(slice_dir) == []


def test_a_run_whose_rounds_made_no_such_commit_is_as_it_was():
    """A commit to the spec repo's `slices/` tree alone comes out empty, and
    an acceptance round that reported no list names none: no section,
    no sentence, no row, no key and no line."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            agent_round("findings", reported(specs, SHA_A),
                        append_phase("2", "Second")),
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("3", "Third")),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        rounds_commit(r, SHA_A)
        r.fake_git.stats = {f"{'96' * 20}..{SHA_A}": ""}
        assert run_to_exit(r) == 0 and not r.script
        for n, prompt in enumerate(reviews_of(r), 1):
            out = slice_dir / "review" / f"diff_r{n}"
            assert [f.name for f in out.glob("*.diff")] == ["repo.diff"]
            assert OWN not in review_diff(slice_dir, n)
            assert (f"\n\n- {repo}: {out / 'repo.diff'} (P{n}: "
                    f"{LEDGER_SUMMARY})\n\nRead the diff from") in prompt
        assert set(load_state(slice_dir)["review"]) == {
            "runs", "cycle", "round", "reviewed", "fix_phases", "unfunded",
            "question"}
        assert unread_lines(slice_dir) == []


def test_the_unread_commits_are_named_once_with_or_without_a_doc_phase():
    """In one line, once Acceptance is over, whatever stopped the run
    before that."""
    for config, docs in ((rc(doc=False), []), (None, [V["doc_done"]])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], *docs,
                agent_round("blocked", reported(repo, SHA_A))],
                repo_root=repo)
            rounds_commit(r, SHA_A, SHA_B)
            assert run_to_exit(r) == 3 and not r.script
            assert unread_lines(slice_dir) == []
            r = ScriptedLoop(slice_dir, [
                agent_round("clean", reported(repo, SHA_B))],
                resume=True, repo_root=repo)
            rounds_commit(r, SHA_A, SHA_B)
            assert run_to_exit(r) == 0
            assert unread_lines(slice_dir) == [
                f"{UNREAD} the run made after the phases it reviewed: "
                f"acceptance r1: {repo} {SHA_A}; acceptance r2: {repo} {SHA_B}"]


def test_doc_phase_runs_on_branch_and_driver_lands_it():
    """Merged into the local base with no gate and no push, whatever the base
    has that origin lacks: it is ahead by the whole slice."""
    for config in (rc(), rc(push=False), rc(test=False, push=False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            ahead = []

            def on_its_branch(loop, ahead=ahead, repo=repo):
                ahead.append(loop.fake_git.branch_at[str(repo)])

            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"],
                (*V["doc_done"], on_its_branch), V["test_clean"]],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert ahead == [DOCS]
            assert r.doc_gate_calls == []
            calls = [c for root, c in r.fake_git.calls if root == repo]
            cut = calls.index(("checkout", "-b", DOCS, "main"))
            assert calls[calls.index(("rebase", "main"), cut) + 1:][:4] == [
                ("rev-list", "--reverse", f"main..{DOCS}"),
                ("checkout", "main"), ("merge", "--ff-only", DOCS),
                ("branch", "-D", DOCS)]
            assert ("rebase", "origin/main") not in calls
            assert pushes(r) == []
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_a_doc_branch_that_does_not_rebase_onto_the_base_blocks():
    """A commit made on the base by hand while the run stood stopped at the
    landing, in the docs' way: the rebase is undone, and nothing merged."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branches.add(DOCS)
        r.fake_git.fails.add(("rebase", "main"))
        try:
            r._land_doc_branch(doc_run("landing"), DOCS, "main")
        except Bailout as exc:
            assert exc.reason == "blocked"
            assert (f"the doc branch {DOCS} does not rebase cleanly onto "
                    "main") in exc.details
        else:
            raise AssertionError("a conflict must bail")
        assert [c for _, c in r.fake_git.mutations("rebase")] == [
            ("rebase", "main"), ("rebase", "--abort")]
        for verb in ("merge", "push"):
            assert not r.fake_git.mutations(verb), f"{verb} ran anyway"


def test_a_primary_left_dirty_at_the_docs_landing_stops_the_run():
    """Nothing is merged over work no commit holds. The resume, once it is
    gone, lands the docs that stand on their branch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, doc_phase=doc_run(
            "landing", phases=["1"], session="sess-old"))
        for left, code in ((" M src/app.py", 3), ("", 0)):
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            r.fake_git.branches.add(DOCS)
            r.fake_git.dirty_roots[str(repo)] = left
            assert run_to_exit(r) == code
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [] if left else [("merge", "--ff-only", DOCS)])
            if left:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "protocol_failure"
                assert "worktree dirty at doc landing" in bail["details"]
                assert not r.spawned


def test_a_resume_at_the_doc_landing_goes_on_from_where_it_stood():
    """A stop on either side of the merge: the branch is landed, or is gone
    and was. No session writes the docs again, and Acceptance follows."""
    for standing in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                "landing", phases=["1"], session="sess-old"))
            r = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                             repo_root=repo)
            if standing:
                r.fake_git.branches.add(DOCS)
            assert run_to_exit(r) == 0 and not r.script
            assert [c for _, c in r.fake_git.mutations("merge")] == (
                [("merge", "--ff-only", DOCS)] if standing else [])
            assert not pushes(r)
            assert load_state(slice_dir)["doc_phase"]["stage"] == "done"


def test_an_interrupted_doc_writer_is_reattached_to_its_branch():
    """What it committed there stands: the branch is not cut again, and the
    run it is in keeps the phases it was handed. With no session to go back
    to, the branch is cut anew."""
    for session in ("sess-crashed", None):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                phases=["1"], spec_base="s0"),
                in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(slice_dir / "doc_phase_result.json"),
                    "session": session, "started_at": "t"} if session
                else None)
            r = SpawningLoop(slice_dir, [V["doc_done"], V["test_clean"]],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add(DOCS)
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script
            calls = [c for _, c in r.fake_git.calls]
            if session:
                assert ("doc-writer", "sess-crashed",
                        driver_config.TIMEOUTS["doc-writer"]) in r.session_resumes
                assert calls.index(("checkout", DOCS)) < calls.index(
                    ("merge", "--ff-only", DOCS))
                assert ("checkout", "-b", DOCS, "main") not in calls
                assert calls.count(("branch", "-D", DOCS)) == 1, "the landing"
            else:
                assert calls.index(("branch", "-D", DOCS)) < calls.index(
                    ("checkout", "-b", DOCS, "main"))
            assert load_state(slice_dir)["doc_phase"]["phases"] == ["1"]


def test_a_phase_a_stop_added_in_the_docs_has_a_run_of_them_of_its_own():
    """The run the stop fell in is finished before that phase runs: its
    session reattached, its verdict on disk taken, or its branch landed. The
    phase's own review and run of the docs follow."""
    for stage, session, wrote in (
            ("writer", "sess-crashed", False), ("writer", "sess-hung", True),
            ("writer", None, True), ("landing", None, False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                      ("2", "Added")])
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            verdict_path = slice_dir / "doc_phase_result.json"
            if wrote:
                verdict_path.write_text(json.dumps(V["doc_done"][1]))
            with_state(slice_dir, **green_sweep(repo), doc_phase=doc_run(
                stage, phases=["1"], spec_base="s0"), in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(verdict_path),
                    "session": session, "started_at": "t"}
                if stage == "writer" else None)
            r = SpawningLoop(slice_dir, [
                *([V["doc_done"]] if stage == "writer" and not wrote else []),
                V["exec_done"], V["review_signoff"], *TAIL], resume=True,
                repo_root=repo)
            r.fake_git.branches.add(DOCS)
            landed = []
            r.announce = lambda text, r=r, landed=landed: landed.append(
                len(r.fake_git.mutations("merge"))) \
                if text.startswith("P2 code-writer") else None
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script, stage
            assert landed == [1], "the docs landed before the phase ran"
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["2"])
            assert [run["phases"] for run in ds["earlier"]] == [["1"]]


def test_a_red_phase_is_in_the_docs_as_any_phase_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], FIXER_IN_SLICE, (*V["exec_done"], mends()),
            V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={(PROJECT, "test")})
        r.fake_git.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        r.fake_git.diff = one_line_diff("a.py")
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2"]
        assert state["doc_phase"]["phases"] == ["1", "2"]
        path = slice_dir / "doc_phase" / "repo.diff"
        assert [line.partition(": git diff")[0]
                for line in path.read_text().splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1", f"{repo} — P2"]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY})\n") in prompt


def test_a_siblings_doc_commits_go_out_with_the_slices_own_push():
    """The doc branch exists in the primary repo only, so a doc edit in
    another repo of the slice is a commit on its base: the push check finds
    it with the rest of the slice's work there, and with `test_phase` off the
    driver's own push takes it."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            (repo / ".aiworkflowrc").write_text(rc(test=test))
            commits_there = (*V["doc_done"], lambda loop, sib=sib: (
                loop.fake_git.unpushed.update({str(sib): "2"})))
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_signoff"], commits_there,
                V["test_clean"]], repo_root=repo)
            nudges = []

            def nudge(prompt, *a, r=r, nudges=nudges, **kw):
                nudges.append(prompt)
                r.fake_git.unpushed.clear()

            r._nudge = nudge
            assert run_to_exit(r) == 0 and not r.script
            if test:
                assert len(nudges) == 1 and f"{sib}" in nudges[0]
                assert "2 commit(s)" in nudges[0] and pushes(r) == []
            else:
                assert not nudges
                assert sorted(pushes(r)) == sorted([(str(repo), "main"),
                                                    (str(sib), "main")])
            # the writer was told where such an edit goes
            prompt = flat(next(p for role, p in r.prompts
                               if role == "doc-writer"))
            assert f"which is checked out in {repo} — the one repo" in prompt
            assert ("is committed on the base branch checked out there, never "
                    "on a new branch.") in prompt
            assert "Never push" in prompt


# -- the wrap-up ----------------------------------------------------------------
#
# One `dev:wrap-up` session between the slice review and the doc phase, on
# branches of its own, landed in the bases or left out whole — and never
# a reason to stop a run (run-loop.md § Wrap-up). The session is
# faked at `run_kc_session` (ScriptedLoop.run); from the hand-back before it on,
# the repos run on FakeGit's ref model, so what reached which branch can be
# read off the refs.

def main_of(loop, root):
    """The commits on the base of a modelled repo, newest first."""
    g, out = loop.fake_git, []
    sha = g.refs[str(root)]["main"]
    while sha:
        out.append(sha)
        sha = g.parents.get(sha)
    return out


def left_out_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())
            ["entries"] if e["headline"].startswith(
                "The wrap-up was left out of the landing: ")]


def test_the_wrap_up_is_skipped_when_nothing_waits():
    """No entry in the report, and one struck: nothing to reconcile. An entry
    the table keeps from it is reason enough to dispatch it."""
    for plant, dispatched in ((lambda d: None, False),
                              (lambda d: (plant_waiting(d),
                                          close_out_edits.strike_entry(
                                              d, "B1", "resolved")), False),
                              (lambda d: close_out_store.append_entry(
                                  d, "Notable events", "a stop", "body",
                                  consequence="none", provenance="witnessed"),
                               True)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            close_out_store.init_report(slice_dir)
            plant(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
            assert run_to_exit(r) == 0
            assert bool(r.wrap_up_sessions) is dispatched
            state = load_state(slice_dir)
            assert (state["wrap_up"]["outcome"] == "skipped") is not dispatched
            assert ("[wrap-up] the close-out report holds no live entry — "
                    "skipped" in (slice_dir / "log.txt").read_text()) \
                is not dispatched
            # the run goes on: the docs, Acceptance
            assert r.doc_gate_calls == []
            assert main_of(r, repo) == ["d1", "m0"]
            assert state["doc_phase"]["stage"] == "done"
            if not dispatched:
                assert not r.fake_git.specs_commits
                assert "wrap-up" not in load_report(slice_dir).split(
                    "\n## ")[0]


def test_the_wrap_up_answers_for_its_work_list_and_for_what_is_owed():
    """Entries the table closes but their author set as due before the push
    or Acceptance are its to settle too. The rest of the report it only
    reconciles."""
    closed = {"trigger": "fault", "impact": "none", "signal": "loud",
              "fix": "design", "area": "plain", "repo": "repo"}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        for headline, extra in (("V01 is worded wrong", {"due": "test"}),
                                ("an address in the tests", {"due": "push"}),
                                ("a slow page", {})):
            close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                         consequence="c", provenance="read P1",
                                         labels=closed, **extra)
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
        r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
        assert run_to_exit(r) == 4, "neither settled: the hold"
        assert close_out_store.live_ids(slice_dir) == {"B1", "B2", "B3", "B4"}
        assert load_state(slice_dir)["wrap_up"]["entries"] == [
            "B1", "B3", "B2"]
        prompt = flat(r.wrap_up_sessions[0]["prompt"])
        assert "1 entry owed before the push — " in prompt
        assert "B3 — an address in the tests" in prompt
        assert "B2 — V01 is worded wrong" in prompt
        assert "a slow page" not in prompt


def test_a_phase_added_while_the_wrap_up_or_the_docs_are_made_runs_first():
    """By the session, or by the operator meanwhile. The wrap-up runs once,
    and the docs again for what merged after them. It runs before Delivery
    looks at anything: its hold would stop the run on what the phase settles."""
    for adder, roles, ds in (
            ("wrap-up", ["code-writer", "code-reviewer", "doc-writer",
                         "test-agent"], (1, ["1", "2"])),
            ("doc-writer", ["doc-writer", "code-writer", "code-reviewer",
                            "doc-writer", "test-agent"], (2, ["2"]))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            in_wrap_up = adder == "wrap-up"

            def adds(loop, slice_dir=slice_dir):
                append_phase("2", "Added")(loop)
                close_out_store.append_entry(slice_dir, "Bugs", "an address goes out",
                                             "b", consequence="it is public",
                                             due="push")

            def settles(loop, slice_dir=slice_dir):
                [eid] = [eid for eid, headline in close_out_store.live_entries(
                    slice_dir, "Bugs") if headline == "an address goes out"]
                close_out_edits.strike_entry(slice_dir, eid, "taken out",
                                             by="code-writer P2 r1")

            script = [V["exec_done"], V["review_signoff"],
                      *([] if in_wrap_up else [(*V["doc_done"], adds)]),
                      (*V["exec_done"], settles), V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo, wrap_ups=[
                (WRAP_DONE, *([adds] if in_wrap_up else []))])
            assert run_to_exit(r) == 0 and not r.script, adder
            assert [role for role, *_ in r.spawned][2:] == roles
            assert len(r.wrap_up_sessions) == 1
            state = load_state(slice_dir)
            assert (state["doc_phase"]["run"],
                    state["doc_phase"]["phases"]) == ds
            last = [p for role, p in r.prompts if role == "doc-writer"][-1]
            assert ("It committed:\n  (no commit on record)\n" in last) \
                is not in_wrap_up
            assert "### P2 — Added ✅ DONE" in (
                slice_dir / "plan.md").read_text()


def test_a_green_wrap_up_lands_in_the_bases_before_the_docs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        g = r.fake_git
        # cut in each repo from its base
        assert [(str(root), c) for root, c in g.calls
                if c[:3] == ("checkout", "-b", WRAP)] == [
            (str(repo), ("checkout", "-b", WRAP, "m0")),
            (str(sib), ("checkout", "-b", WRAP, "s0"))]
        # the dispatch: the role's model and timeout, the work list, a row
        # per repo, the verbs, the spec repo and the verdict file
        [session] = r.wrap_up_sessions
        assert (session["agent"], session["model"], session["effort"],
                session["timeout"]) == ("wrap-up", "opus", "xhigh", 7200)
        prompt = session["prompt"]
        assert prompt.startswith("Slice 074_test_slice is built")
        assert ("- What waits for you, as `worklist` prints it now, what is "
                "owed before the\n  push and the test phase under it. `list` "
                "prints the whole report, which is\n  yours to reconcile:\n"
                "  1 entry waits for the wrap-up\n"
                "  B1 · label — give it its labels from its text\n") in prompt
        for root in (repo, sib):
            assert (f"  - {root} — branch {WRAP} — check: the "
                    "targeted tests of what you changed, in one process, then "
                    f"`kc project lint` and `kc project build` from {root}, "
                    "each with `--project <component>`") in prompt
        # the suites are the driver's alone (AIWF-313)
        assert prompt.count("`kc project test`") == 2 == prompt.count(
            "Not `kc project test`: the driver runs the suites once, after "
            "your hand-back.")
        # every row naming a `--project <component>` gate says what exit 3 is
        assert prompt.count(gate_commands.NOTHING_RAN_HINT) == 2
        verbs = "\n".join("  " + v for v in close_out.verb_usage(
            "worklist", "show", "list", "relabel", "restate", "propose", "fold",
            "amend").splitlines())
        assert ("  The other verbs the wrap-up uses, with their arguments:\n"
                + verbs + "\n") in prompt
        # note and strike are the dispatch line's, once
        assert prompt.count("close_out.py note <close-out.md> <id>") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert f"The spec repo is {r.spec_root}." in prompt
        assert "a fold into another slice — goes on" in prompt
        assert "The plan holds" not in prompt
        assert f"Write your verdict to {slice_dir / 'wrap_up_result.json'}." \
            in prompt
        # gated: the sibling with a whole-repo phase's gate, the primary with
        # its own on the wrap-up branch, each once
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        assert r.doc_gate_calls == [True] and r.bare_gate_calls == []
        # landed: each base fast-forwarded, the docs written over it, and
        # nothing pushed by the driver
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert pushes(r) == []
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert (wu["outcome"], wu["entries"], wu["session"], wu["green"]) == \
            ("landed", ["B1"], "sess-wrap-1", True)
        assert wu["repos"] == {
            str(root): {"branch": WRAP, "base": base, "head": made,
                        "own": {"commits": [made], "tree": None}}
            for root, base, made in ((repo, "m0", W1), (sib, "s0", SW1))}
        assert wu["store"] == "spec1"
        assert g.specs_commits[0] == \
            "slice 074: close-out report before the wrap-up"
        rows = [h for h in state["history"]
                if h["role"] in ("wrap-up", "wrap-up-gate")]
        assert [(h["role"], h["outcome"]) for h in rows] == \
            [("wrap-up", "done"), ("wrap-up-gate", "green")]
        assert rows[0]["fixed"] == ["B1"] and rows[0]["left"] == []
        assert rows[0]["words"] == ["P2"]
        assert "unknown_key" not in rows[0]
        assert rows[0]["session"] == "sess-wrap-1" and rows[0]["transcript"]
        assert rows[1]["repo"] == str(sib)
        # rendered and committed after it, with the strike
        report = load_report(slice_dir)
        assert "### ~~B1 — a page reads wrong~~" in report
        assert "slice 074: close-out report after the wrap-up" \
            in g.specs_commits
        assert "wrap-up landed · doc phase done · 1 delivery · " in " ".join(report.split())
        assert state["doc_phase"]["stage"] == "done"


def test_the_wrap_up_is_told_of_the_criteria_whatever_phases_the_project_runs():
    """They are ruled after it, and it rewords one that says otherwise than
    the plan."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(test=test))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo),
                             repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0
            [session] = r.wrap_up_sessions
            assert (f"the slice folder is {slice_dir}.\n"
                    "- The slice's acceptance criteria are in "
                    f"{slice_dir / 'verification.json'}. They are ruled\n"
                    "  after you, each as it is worded.\n- Never push") \
                in session["prompt"]
            assert (f"- Mechanical residue is {run_loop.MECHANICAL_RESIDUE}."
                    "\n") in session["prompt"]


def test_the_wrap_up_is_named_the_files_the_slice_changed_and_no_diff():
    """The files of what its phases landed and its own rounds committed, never
    what stood on the base beside them, such as another slice's work taken in
    from origin. A diff it reads goes through the redactor, and a path the plan
    marks never to print is held out of it and of the list."""
    for never, cap in ((True, 40), (False, 1)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            if never:
                plan = slice_dir / "plan.md"
                plan.write_text(plan.read_text().replace(
                    f"Target: {PROJECT}\n", f"Target: {PROJECT}\nNever print: "
                    "deploy/key.enc, deploy/pass.txt\n", 1))
                sh(specs, "commit", "-qam", "the plan")
            (repo / "deploy").mkdir()

            def key(loop, repo=repo):
                commit_file(repo, "deploy/key.enc", "k3y\n", "P1: the key")

            def beside(loop, repo=repo):
                commit_file(repo, "other.py", "o\n", "another slice's")
                sha = commit_file(repo, "test_app.py", "t\n", "a fixer's")
                loop._base_dispatch("test-fixer", 1)["commits"] = [
                    {"repo": str(repo), "sha": sha}]

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "app.py", "app = 2\n",
                                                "P1: the app", key)),
                coded(repo, sib)[1], (*V["review_signoff"], beside),
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: None)])
            with patched(driver_config, SLICE_FILES_CAP=cap):
                assert run_to_exit(r) == 0 and not r.script
            [session] = r.wrap_up_sessions
            prompt = session["prompt"]
            listed = slice_dir / "wrap_up_files.txt"
            named = ("`app.py`, `test_app.py`" if never
                     else f"3, listed in {listed}")
            assert (f"  - {repo} — branch {WRAP} — the files the slice changed "
                    f"there: {named} — check: ") in prompt
            assert (f"  - {sib} — branch {WRAP} — the files the slice changed "
                    "there: `chart.yaml` — check: ") in prompt
            assert listed.exists() is not never
            if not never:
                assert listed.read_text().splitlines() == [
                    f"{repo}/{name}"
                    for name in ("app.py", "deploy/key.enc", "test_app.py")]
            assert "what the slice changed there" not in prompt
            tool = plugin_install.TOOLS_DIR / "redact_secrets.py"
            assert (f"git -C <repo> diff <range> -- <path> | python3 {tool} "
                    "--root <repo> <range>") in prompt
            assert ("never to print" in prompt) is never
            assert (f"  - {repo}: `deploy/key.enc`, `deploy/pass.txt` — `-- . "
                    "':(exclude)deploy/key.enc' ':(exclude)deploy/pass.txt'`\n"
                    in prompt) is never


def left_out_run(tmp, step, reason, outcome, **kw):
    """A slice with a sibling whose wrap-up is left out: `step(repo, sib)`
    is the wrap-up's script step. Checks what every soft failure leaves —
    exit 0, no wrap-up commit on any base, the store as
    the wrap-up found it, the event in the record, the outcome and its
    reason, the history row — and returns the loop and the slice."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    plant_waiting(slice_dir)
    r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                     wrap_ups=[step(repo, sib)], **kw)
    r._nudge = lambda *a, **k: None
    assert run_to_exit(r) == 0
    g = r.fake_git
    assert main_of(r, repo) == ["d1", "m0"]
    assert main_of(r, sib) == ["s0"]
    assert pushes(r) == []
    # the branches stay, unmerged
    assert g.refs[str(sib)].get(WRAP) in (SW1, "s0")
    # the store as the wrap-up found it, each entry it was given noted that
    # it was left out (AIWF-143), the one event beside it
    store = json.loads((slice_dir / "close-out.json").read_text())
    [event] = left_out_event(slice_dir)
    [b1] = [e for e in store["entries"] if e["id"] == "B1"]
    [note] = [n for n in b1["notes"] if n.get("history") == close_out_entry.DROPPED]
    assert note["by"] == "the run loop"
    assert ("and was left out of the landing: " + reason) in note["text"][0]
    for e in store["entries"]:
        e["notes"] = [n for n in e["notes"]
                      if n.get("history") != close_out_entry.DROPPED]
    assert [e for e in store["entries"] if e["id"] != event["id"]] \
        == r.store_at_dispatch["entries"]
    assert event["headline"].startswith(
        "The wrap-up was left out of the landing: " + reason)
    assert f"`{WRAP}` at" in "\n".join(event["body"])
    # where it left commits, the event asks to land them (AIWF-176): the
    # branch per repo, and the store's commits before it and as it left it
    committed = {str(root): g.refs[str(root)][WRAP]
                 for root, base in ((repo, "m0"), (sib, "s0"))
                 if g.refs[str(root)].get(WRAP) not in (None, base)}
    if committed:
        assert event["consequence"] == run_loop.WRAP_UP_LANDING_CONSEQUENCE
        assert event["proposal"].startswith(
            "fix now: land the wrap-up's branches — ")
        assert event["proposal"].endswith(" — gated once over them")
        record = event["left_out"]
        assert {row["repo"]: row["head"] for row in record["branches"]} \
            == committed
        assert [g.specs_commits[int(record[key][4:]) - 1]
                for key in ("store", "before")] == [
            "slice 074: close-out report as the wrap-up left it, before it is "
            "taken back", "slice 074: close-out report back to where it stood "
            f"before the wrap-up ({r.state['wrap_up']['store']})"]
        assert record["entries"] == ["B1"]
        assert close_out_routes.route(event)[0] == "operator:landing"
    else:
        assert event["consequence"].startswith("none in this run")
        assert "left_out" not in event and not event["proposal"]
    # never on the wrap-up's own list
    assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
    report = load_report(slice_dir)
    assert f"{event['id']} — The wrap-up was left out" in report
    assert "wrap-up left out" in " ".join(report.split())
    state = load_state(slice_dir)
    assert state["wrap_up"]["outcome"] == "left_out"
    assert state["wrap_up"]["reason"].startswith(reason)
    assert [h["outcome"] for h in state["history"]
            if h["role"] == "wrap-up"] == [outcome]
    assert state["run_phase"] == "done"
    assert not (slice_dir / "bailout.json").exists()
    return r, slice_dir, repo, sib


def test_a_wrap_up_that_times_out_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (TIMED_OUT,
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out after 7200s", "timeout")
    # a verdict written before the wedge is not taken: a timeout is a timeout
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: ((TIMED_OUT, WRAP_DONE),
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out", "timeout")


def test_a_wrap_up_without_a_verdict_is_left_out_without_a_nudge():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: ("done, I think",
                                    wrap_up_fixes(repo, sib)),
            "it wrote no verdict", "invalid")
        assert len(r.wrap_up_sessions) == 1


def test_a_wrap_up_with_an_invalid_verdict_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "question", "summary": "?"}, wrap_up_fixes(repo, sib)),
            "its verdict is invalid (outcome 'question')", "invalid")


def test_a_blocked_wrap_up_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "blocked", "summary": "the gate cannot run"},
            wrap_up_fixes(repo, sib)),
            "it answered blocked: the gate cannot run", "blocked")


def test_a_wrap_up_that_leaves_changes_uncommitted_is_left_out():
    def dirt(loop):
        loop.fake_git.dirty_roots[str(loop.sib)] = " M chart.yaml"

    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def effect(loop):
                loop.sib = sib
                wrap_up_fixes(repo, sib, then=dirt)(loop)
            return WRAP_DONE, effect
        r, slice_dir, repo, sib = left_out_run(
            tmp, step, "it left uncommitted changes in Sibling, or somebody "
                       "made them there meanwhile (put aside, on "
                       f"{WRAP})", "done")
        # taken off where it left them
        assert [c for root, c in r.fake_git.calls
                if str(root) == str(sib) and c[:2] == ("reset", "--hard")]
        assert r.fake_git.dirty_roots[str(sib)] == ""


def test_a_wrap_up_that_commits_outside_its_branches_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def outside(loop):
                loop.fake_git.commit_on(repo, "main", "stray1")
            return WRAP_DONE, wrap_up_fixes(repo, sib, then=outside)
        r, *_ = left_out_run(
            tmp, step, "it committed outside its branches (main in repo "
                       "moved to stray1, kept on `aside/074-wrap-up`)", "done")
        # the base put back before the docs were written on it
        assert "stray1" not in r.fake_git.refs[str(Path(tmp) / "repo")].values()


def test_no_wrap_up_goes_into_a_repo_with_uncommitted_changes():
    """In any repo it would branch: it would carry them into its commits, or
    the driver discard them behind it. They are put aside, and it goes in."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2],
            (*V["review_signoff"], lambda loop: (sib / "notes.txt").write_text(
                "the operator's, uncommitted\n")),
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        [row], [event] = put_asides(slice_dir)
        assert (row["repo"], row["step"]) == (str(sib), "found")
        assert (Path(row["untracked"]) / "notes.txt").read_text() \
            == "the operator's, uncommitted\n"
        assert "as the run came to work there" in "\n".join(event["body"])
        assert not (sib / "notes.txt").exists()


def test_what_another_session_does_in_a_shared_repo_is_none_of_the_wrap_ups():
    """A code repo kc marks shared, which the wrap-up never branches: a commit
    another session makes on its base while the wrap-up works, and an edit it
    leaves uncommitted, stay, and the wrap-up lands."""
    for work in (lambda sib: commit_file(sib, "other.yaml", "o\n", "another's"),
                 lambda sib: ((sib / "chart.yaml").write_text("another's\n"),
                              (sib / "new.yaml").write_text("another's\n"))):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def in_worktree(loop):
                [chart] = loop.worktree_root.rglob("chart.yaml")
                commit_file(chart.parent, "chart.yaml", "chart: 2\n",
                            "P2: the chart")

            before = []

            def meanwhile(loop, sib=sib, work=work, before=before):
                work(sib)
                before.append((real_log(sib), sh(sib, "status", "--porcelain")))

            r = RealGitLoop(slice_dir, [
                coded(repo, sib)[0], (*V["exec_done"], in_worktree),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page", meanwhile))])
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0
            wu = load_state(slice_dir)["wrap_up"]
            assert (wu["outcome"], wu["reason"]) == ("landed", None)
            assert list(wu["repos"]) == [str(repo)]
            assert before == [(real_log(sib), sh(sib, "status", "--porcelain"))]
            assert real_log(repo)[0] == "B1: the page"


def test_a_red_sibling_gate_leaves_the_whole_wrap_up_out():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
            "and is green without them (output in ", "done",
            wrap_gates=[False, False])
        # the primary, gated last, was never reached
        assert r.doc_gate_calls == []
        rows = [h for h in load_state(r.slice_dir)["history"]
                if h["role"] == "wrap-up-gate"]
        assert [(h["outcome"], h.get("without")) for h in rows] == [
            ("red", None), ("red", None), ("green", APP_TEST)]


def test_a_sibling_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """One red is one sample (AIWF-143): the same tree is gated once more
    before anything is left out, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False, True])
        assert run_to_exit(r) == 0
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))] * 2
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        assert main_of(r, repo) == ["d1", W1, "m0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "wrap-up-gate"] == ["red", "green"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()


def test_a_primary_gate_red_with_its_commits_and_green_without():
    with tempfile.TemporaryDirectory() as tmp:
        r, slice_dir, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in repo is red with its commits on two runs, and "
            "is green without them", "done", doc_gates=[False, False])
        # red on the wrap-up branch twice, the same tree; the sibling's gate
        # was green, and its commits are left out too
        assert r.wrap_gate_calls
        assert r.doc_gate_calls == [False, False]
        assert r.bare_gate_calls == [APP_TEST.split()]
        assert (f"[wrap-up] `{APP_TEST}` in repo is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()
        # the entry the wrap-up fixed says so in the document, never that no
        # wrap-up reached it
        doc = (slice_dir / "close-out.md").read_text()
        assert "Not reached" not in doc
        assert ("**Reached, not landed.** The wrap-up reached this entry and "
                f"fixed it in `{W1}`, and was left out of the landing: "
                f"`{APP_TEST}` in repo is red with its commits on two runs, "
                "and is green without them (output in "
                f"{slice_dir / 'doc_gate_r2.log'}). What it committed stays on "
                f"`{WRAP}`, unmerged, and the entry is back as it stood before "
                "the wrap-up.\n\nIn its words: fixed\n\n**Unlabelled.** The "
                "entry carries no labels") in doc


def test_a_primary_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 031 (AIWF-143): one timeout in 497 tests red the gate with
    the wrap-up's commits, the run without them was green, and five fixes
    were thrown away on one sample. The same tree is gated once more first,
    and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=[False, True])
        assert run_to_exit(r) == 0
        # red, then green on the same branch — no run without its commits
        assert r.doc_gate_calls == [False, True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        assert "base_reds" not in state["wrap_up"]


def test_a_red_the_base_has_too_is_a_card_request_and_the_wrap_up_lands():
    """Red twice with the wrap-up's commits and once without them, in the
    primary and in a sibling: each gate goes on past the command, and the
    report names the suite, once, with the three logs."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2,
                         bare_gates=[False])
        assert run_to_exit(r) == 0
        assert r.doc_gate_calls == [False, False, True]
        # the sibling's one component is passed over: nothing left to run
        assert len(r.wrap_gate_calls) == 3
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert not left_out_event(slice_dir)
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert wu["outcome"] == "landed"
        # the full test run was made on those very bases: it stands
        assert state["sweep_runs"] == 1
        logs = {"Sibling": [f"wrap_up_gate_r{n}.log" for n in (1, 2, 3)],
                "repo": ["doc_gate_r1.log", "doc_gate_r2.log",
                         "wrap_up_gate_r5.log"]}
        assert [(Path(red["repo"]).name, red["cmd"],
                 [Path(log).name for log in red["logs"]])
                for red in wu["base_reds"]] == [
            (name, APP_TEST, logs[name]) for name in ("Sibling", "repo")]
        store = json.loads((slice_dir / "close-out.json").read_text())
        defects = [e for e in store["entries"] if e["kind"] == "defect"
                   and e["id"] != "B1"]
        assert [e["headline"] for e in defects] == [
            f"{name}/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too" for name in logs]
        for entry, name in zip(defects, logs, strict=True):
            assert close_out_routes.route(entry, close_out_slices.touched_repos(
                slice_dir))[0] == "card:author"
            assert entry["proposal"].startswith(
                f"card: make {name}/{PROJECT}'s test pass every time")
            assert ("The full test run before it did not leave this red, so "
                    "it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            for log in logs[name]:
                assert str(slice_dir / log) in "\n".join(entry["body"])
        assert (f"[wrap-up] `{APP_TEST}` in repo is red without its commits "
                f"too ({slice_dir / 'wrap_up_gate_r5.log'}) — the base's red, "
                "and the wrap-up is not left out over it") \
            in (slice_dir / "log.txt").read_text()


def test_a_suite_the_full_run_noted_keeps_no_wrap_up_out_and_has_one_entry():
    """In the primary repo and in a sibling: red with the wrap-up's commits
    and without them, as the full test run left it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        script = wrap_script(repo, sib)
        r = ScriptedLoop(
            slice_dir, [script[0], FIXER_UNPLACED, FIXER_UNPLACED,
                        *script[1:]], repo_root=repo,
            sweep_reds={(PROJECT, "test")},
            wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
            wrap_gates=[False] * 3, doc_gates=[False] * 2, bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        noted = {Path(rec["repo"]).name: rec["entry"]
                 for rec in state["noted_reds"]}
        assert sorted(noted) == ["Sibling", "repo"]
        assert state["wrap_up"]["outcome"] == "landed"
        assert len(state["wrap_up"]["base_reds"]) == 2
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *noted.values()}
        for name in noted:
            assert (f"[wrap-up] {name}/{PROJECT}'s red is the one the full "
                    "test run noted — no second entry") \
                in (slice_dir / "log.txt").read_text()


def test_a_base_red_is_entered_also_where_the_wrap_up_is_left_out():
    """For another red, its own in the primary repo: the store goes back, and
    the sibling's red, the base's, is in the report all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False] * 3, doc_gates=[False] * 2)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert f"`{APP_TEST}` in repo is red with its commits" \
            in left_out_event(slice_dir)[0]["headline"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]
                if e["kind"] == "defect" and e["id"] != "B1"] == [
            f"Sibling/{PROJECT}'s test was red under the wrap-up's gate, and "
            "without the wrap-up's commits too"]


def past_the_gates_time():
    raise subprocess.TimeoutExpired("kc", driver_config.GATE_TIMEOUT)


def wrap_up_judged(tmp, runs, config=None, primary=True, prints=(),
                   noted=None):
    """The wrap-up's gate over a backend suite that goes as `runs` do, two
    with its commits and one without them, each printing its text of `prints`,
    behind a frontend's that says what it counted: (the loop, the repo, the
    wrap-up's record, why it was left out, None where it was not). `noted` is
    the red the full test run noted there, as `noted_red` is given it, and
    under `of` the name of the repo it is of, where that is another."""
    r, repo = selecting_tail(tmp, config or rc(), suites={
        ("backend", "gate"): list(runs)})
    wrap_up_branches(repo)
    if not primary:     # `repo` stands for a sibling
        r.repo_root = Path(tmp) / "primary"
        r._wrap_up_gate_exec = types.MethodType(RunLoop._wrap_up_gate_exec, r)
    texts, real = list(prints), r._runs

    def printing(where, argv, cwd, log_file, env):
        rc_ = real(where, argv, cwd, log_file, env)
        if argv[2:] == ["test", "--project", "frontend"]:
            log_file.write(kc_said("frontend", "  OK  ",
                                   "==== 88 passed in 80.1s ===="))
        elif argv[2] == "test" and texts:
            log_file.write(texts.pop(0))
        return rc_

    r._runs = printing
    wu, reason = gate_record(r), None
    if noted is not None:
        noted = dict(noted)
        noted_red(r, repo.with_name(noted.pop("of", repo.name)), "backend",
                  **noted)
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, repo, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        reason = e.reason
    # live on the base, though the sweep's green on its tree stands for any
    # other gate there
    assert [c for c, *_ in r.test_runs].count("backend") == 3
    assert sh(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    return r, repo, wu, reason


EVERY_GATE = ((rc(), True), (DOC_SELECTING_RC, True), (rc(), False))


def test_a_test_red_only_with_the_wrap_ups_commits_leaves_it_out():
    """The suite is red without them too, and that alone says nothing: the
    base's run has to show the very red as its own. By the lists, a test red
    both times with the commits is red there; where a run left no list, the
    two are held against that run as a phase gate's are against the merge
    base's. A run there that stopped before its list, or ran out of time,
    measured nothing."""
    passed = f"and without them `{T_SORT}` passed"
    nothing = "and the run without them {}, so nothing shows it as older"
    red = "is red with its commits on two runs, "
    for runs, why in (
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])],
             red + passed),
            # they broke a test, and the base's run stopped before its list
            ([(1, [T_SORT])] * 2 + [(1, None)],
             red + nothing.format("listed no failing test")),
            ([(1, [T_SORT])] * 2 + [past_the_gates_time],
             red + nothing.format("timed out")),
            # they broke the suite before its first test; the base's has an
            # older red
            ([(1, None)] * 2 + [(1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, None), (1, [T_SORT]), (1, [T_OLD])],
             red + nothing.format("went red on other tests")),
            ([(1, [T_SORT]), (1, None), (1, None)],
             red + nothing.format("went red without a sign that it ran a "
                                  "test")),
            # one symptom with them and another without
            ([past_the_gates_time] * 2 + [(1, [T_OLD])],
             "timed out with its commits on two runs, "
             + nothing.format("went red in its time")),
            ([(1, [T_SORT]), past_the_gates_time, past_the_gates_time],
             "went red and timed out with its commits, "
             + nothing.format("timed out")),
            # a red the base shows as its own, beside a flake in the first
            # run, in the second or in each
            ([(1, [T_SORT, T_OLD]), (1, [T_OLD]), (1, [T_OLD, T_RACE])], None),
            ([(1, [T_OLD]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, [T_OLD, T_RACE]), (1, [T_OLD, T_SORT]), (1, [T_OLD])], None),
            ([(1, None)] * 3, None), ([past_the_gates_time] * 3, None)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary)
                logs = r.slice_dir
                last = logs / (("doc_gate" if primary else "wrap_up_gate")
                               + "_r2.log")
                bare = logs / f"wrap_up_gate_r{1 if primary else 3}.log"
                if why is None:
                    assert reason is None, reason
                    [base] = wu["base_reds"]
                    assert "flaky" not in base
                    assert base["tests"] == (
                        runs[-1][1] if isinstance(runs[-1], tuple) else None)
                    continue
                assert reason == (f"`{BACK}` in repo {why} (output in {last} "
                                  f"and {bare})")
                assert "base_reds" not in wu


def test_a_red_no_test_had_twice_with_the_wrap_ups_commits_is_nobodys():
    """PilotApp slice 084's: two runs red on two flakes. The commits stay
    whatever the run without them came to, and the report asks for the suite's
    card."""
    for bare in ((0, []), (1, [T_OLD]), (1, None), past_the_gates_time):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(
                    tmp, [(1, [T_SORT]), (1, [T_RACE]), bare], config, primary)
                assert reason is None, reason
                [red] = wu["base_reds"]
                assert red["flaky"] == [[T_SORT], [T_RACE]]
                assert (f"[wrap-up] `{BACK}` in repo went red on other tests "
                        "each time with its commits, and on none twice ("
                        f"{red['logs'][-1]} is the run without them) — "
                        "nobody's red, and the wrap-up is not left out over it"
                        ) in log_of(r)
                close_out_store.init_report(r.slice_dir)
                # a fix phase moved the base since: a flake is one all the same
                r._wrap_up_decide(wu, "landed")
                assert "red_since" not in r.state["gate_sweep"]
                entry, route = the_one_entry(r.slice_dir)
                assert route == "card:author"
                assert entry["headline"] == (
                    "repo/backend's test was red under the wrap-up's gate, on "
                    "other tests each time")
                said = flat("\n".join(entry["body"]))
                assert flat(
                    f"first on `{T_SORT}`, then on `{T_RACE}`. No test was red "
                    "in both runs, so the red is not the wrap-up's, and those "
                    "tests are flaky.") in said
                assert (f"Red without the commits: `{T_OLD}`." in said) \
                    is (bare == (1, [T_OLD]))


def test_without_a_list_the_runners_summary_says_whose_a_red_is():
    """The names its runner prints, whole from kc's file of the output: kc's
    own lines are the last few alone, the same in every run here. Each of the
    two runs with the commits has to be the base's red."""
    def printed(tmp, names):
        full = Path(tmp) / f"full-{len(list(Path(tmp).glob('full-*')))}.log"
        said = pytest_red(*names) if names else COVERAGE_BAR
        full.write_text("\n".join(said) + "\n")
        last = [f"    FAILED {T_OLD} - assert 0\n"] if names else []
        return (f"backend: uv run pytest    [FAILED]\n{''.join(last)}"
                f"    {said[-1]}\nfull output: {full}\n")

    both, bar = [T_SORT, T_OLD], None
    for lists, prints, broke in (
            # one of them red on its coverage bar alone, which names none
            ([None] * 3, ([T_SORT], [T_SORT], bar), True),
            ([None] * 3, (bar, bar, [T_OLD]), True),
            ([None] * 3, (bar, bar, bar), False),
            ([None] * 3, (both, both, [T_OLD]), True),
            ([None] * 3, (both, both, both), False),
            ([None, [T_SORT], [T_OLD]], ([T_OLD], [T_SORT], [T_OLD]), True)):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                *_, wu, reason = wrap_up_judged(
                    tmp, [(1, names) for names in lists], config, primary,
                    prints=[printed(tmp, names) for names in prints])
                assert (reason is not None) is broke, reason
                assert ("base_reds" in wu) is not broke
                assert not broke or ("the run without them went red on other "
                                     "tests") in reason


def test_a_test_the_full_run_noted_is_nobodys_under_the_wrap_ups_gate():
    """A flake of that run's, red twice with the commits and green once
    without them, is no work of theirs: it has its entry, and has no full run
    made again. A test beside it that they alone turned red still leaves them
    out; one the base has too gets an entry for itself. A note that names no
    test spares none: nothing says that the red is that one."""
    def printed(*names):
        return kc_said("backend", "FAILED", *pytest_red(*names))

    red, green = (1, [T_RACE]), (0, [])
    both = (1, [T_RACE, T_SORT])
    unlisted = [(1, None), (1, None), (0, None)]
    summed_up = [printed(T_SORT)] * 2 + [""]
    for runs, noted, prints, comes in (
            ([red, red, green], {"listed": [T_RACE]}, (), "noted"),
            ([red, red, red], {"listed": [T_RACE, T_OLD]}, (), "noted"),
            ([red, red, past_the_gates_time], {"listed": [T_RACE]}, (),
             "entered"),
            ([both, both, (1, [T_SORT])], {"listed": [T_RACE]}, (), "entered"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE, T_OLD]}, (),
             "noted"),
            ([red, (1, [T_OLD]), green], {"listed": [T_RACE]}, (), "flaky"),
            ([both, both, green], {"listed": [T_RACE]}, (), "left out"),
            ([both, both, (1, [T_RACE])], {"listed": [T_RACE]}, (),
             "left out"),
            ([red, red, green], {"of": "Other", "listed": [T_RACE]}, (),
             "left out"),
            # by its runner's names, in a project that lists none
            (unlisted, {"printed": printed(T_SORT)}, summed_up, "noted"),
            (unlisted, {"printed": printed(T_OLD)}, summed_up, "left out"),
            (unlisted, {}, summed_up, "left out"),
            (unlisted, {}, (), "left out"),
            # a hang is no red that run noted, which stops on its own
            ([past_the_gates_time] * 3, {}, (), "entered")):
        for config, primary in EVERY_GATE:
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                r, repo, wu, reason = wrap_up_judged(tmp, runs, config,
                                                     primary, prints, noted)
                assert (reason is not None) is (comes == "left out"), reason
                if reason:
                    assert "base_reds" not in wu
                    continue
                [base] = wu["base_reds"]
                assert base.get("noted", False) is (comes == "noted")
                close_out_store.init_report(r.slice_dir)
                r._wrap_up_decide(wu, "landed")
                # a fix phase moved the base since
                owed = "red_since" in r.state["gate_sweep"]
                assert owed is (comes == "entered")
                if comes == "noted":
                    assert ("[wrap-up] repo/backend's red is the one the full "
                            "test run noted — no second entry") in log_of(r)
                if comes != "flaky":
                    assert entries_in_full(r.slice_dir) == ""


def test_a_red_on_another_test_of_a_noted_suite_has_an_entry_of_its_own():
    """That run's note is on record for one test, and the base is red on
    another: one entry more, which names that one alone."""
    said = "Red without the commits: `{}`."
    for noted, runs, prints, named in (
            ({"listed": [T_RACE]}, [(1, [T_RACE, T_OLD])] * 3, (), T_OLD),
            ({"printed": kc_said("backend", "FAILED", *pytest_red(T_SORT))},
             [(1, None)] * 3, [kc_said("backend", "FAILED", *pytest_red(
                 T_SORT, T_OLD))] * 3, T_OLD)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo, wu, reason = wrap_up_judged(tmp, runs, prints=prints,
                                                 noted=noted)
            assert reason is None, reason
            [red] = wu["base_reds"]
            assert "noted" not in red
            close_out_store.init_report(r.slice_dir)
            red.pop("moved", None)  # as on the commit that run was made on
            r._wrap_up_decide(wu, "landed")
            entry, route = the_one_entry(r.slice_dir)
            assert route == "card:author"
            body = flat("\n".join(entry["body"]))
            assert said.format(named) in body
            assert ("What the full test run noted of this suite has an entry "
                    "of its own.") in body
            assert T_RACE not in body and T_SORT not in body


def test_a_red_the_base_has_too_hides_no_red_of_the_wrap_ups_behind_it():
    """Two components changed in one repo: the first's suite is red without
    the commits too, the second's by them alone."""
    for config, primary in EVERY_GATE:
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, config, suites={
                ("frontend", "gate"): [(1, [T_OLD])] * 3,
                ("backend", "gate"): [(1, [T_SORT])] * 2 + [(0, [])]})
            wrap_up_branches(repo)
            if not primary:
                r.repo_root = Path(tmp) / "primary"
                r._wrap_up_gate_exec = types.MethodType(
                    RunLoop._wrap_up_gate_exec, r)
            wu = gate_record(r)
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
                raise AssertionError("it landed")
            except loop_errors.WrapUpLeftOut as e:
                assert e.reason.startswith(
                    f"`{BACK}` in repo is red with its commits on two runs, "
                    "and is green without them (")
            assert [red["cmd"] for red in wu["base_reds"]] == [FRONT]


def test_a_siblings_lint_red_with_the_wrap_ups_commits_leaves_it_out():
    """No test is: its suites are never reached."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        r.repo_root = Path(tmp) / "primary"
        ran = []

        def gate(argv, cwd, log_file, env=None):
            ran.append((f"{argv[4]} {argv[2]}",
                        sh(repo, "rev-parse", "--abbrev-ref", "HEAD")))
            return 1 if ran[-1] == ("backend lint", WRAP) else 0

        r._wrap_up_gate_exec = gate
        try:
            with in_the_split(r):
                r._wrap_up_gate(gate_record(r), repo, WRAP, "main")
            raise AssertionError("it landed")
        except loop_errors.WrapUpLeftOut as e:
            assert e.reason.startswith(
                "`kc project lint --project backend` in repo is red with its "
                "commits on two runs, and is green without them (")
        assert ran == [("frontend lint", WRAP), ("backend lint", WRAP),
                       ("backend lint", WRAP), ("backend lint", "main")]


def test_a_siblings_lint_whose_tool_this_pod_lacks_is_no_red():
    """As in the primary repo: nothing the wrap-up changed can fix it, and the
    gate goes on to the suites, where a red one of its own leaves it out."""
    for broke in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, rc())
            wrap_up_branches(repo)
            r.repo_root = Path(tmp) / "primary"
            ran = []

            def gate(argv, cwd, log_file, env=None, broke=broke, repo=repo,
                     ran=ran):
                ran.append(f"{argv[4]} {argv[2]}")
                if argv[2] == "lint":
                    log_file.write(CEXEC_MISSING)
                    return 1
                return int(broke and ran[-1] == "backend test" and sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") == WRAP)

            r._wrap_up_gate_exec = gate
            wu, reason = gate_record(r), None
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
            except loop_errors.WrapUpLeftOut as e:
                reason = e.reason
            assert "[wrap-up] `kc project lint --project backend` in repo " \
                "unrunnable — cexec tool" in log_of(r)
            assert "base_reds" not in wu and (reason is not None) is broke
            assert ("is green without them" in reason) if broke else \
                ran == verbs("frontend", "backend")


def test_what_a_run_past_its_time_listed_says_nothing_of_the_red():
    """Two runs with the commits hang, a flake listed before each does, and
    another each time: that is a hang of theirs and no two flakes."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        flakes = [T_SORT, T_RACE]

        def runs(where, argv, cwd, log_file, env):
            if argv[2:] != ["test", "--project", "backend"] or sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") != WRAP:
                return 0
            Path(env[failed_tests.FAILED_TESTS_ENV]).write_text(
                f"{flakes.pop(0)}\n")
            past_the_gates_time()

        r._runs = runs
        reason = wrap_up_gated(r, gate_record(r))
        assert not flakes and reason.startswith(
            f"`{BACK}` in repo timed out with its commits on two runs, and is "
            "green without them (")


def test_a_red_a_ruling_accepts_leaves_no_wrap_up_out_in_a_sibling_either():
    """Passed over after its one run, as in the primary repo: no run without
    the commits, no defect and no card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        why = "red before this slice, ANS-99"
        ruled_plan(slice_dir, f"accept {PROJECT} test — {why}",
                   f"accept ../Sibling test — {why}",
                   body=phase_section("1", "Chart change", "../Sibling"))
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         sweep_reds={(PROJECT, "test")},
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert "base_reds" not in state["wrap_up"]
        assert state["sweep_runs"] == 1
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["id"] for e in store["entries"]
                if e["kind"] == "defect"] == ["B1"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red, accepted by "
                f"plan.md's `## Driver rulings` ({why}) — the gate goes on") \
            in (slice_dir / "log.txt").read_text()


def test_a_ruling_on_another_command_accepts_no_red_suite_in_a_sibling():
    """On that repo's lint, or on the primary's component of the same name:
    the suite the wrap-up broke there leaves it out."""
    for ruling in (f"accept {PROJECT} test", "accept ../Sibling lint"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            ruled_plan(slice_dir, f"{ruling} — red before this slice, ANS-99",
                       body=phase_section("1", "Chart change", "../Sibling"))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False, False, True])
            assert run_to_exit(r) == 0 and not r.script
            wu = load_state(slice_dir)["wrap_up"]
            assert wu["outcome"] == "left_out", ruling
            assert wu["reason"].startswith(
                f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
                "and is green without them (")


APP_BUILD = f"kc project build --project {PROJECT}"


class BuildingLoop(RealGitLoop):
    """RealGitLoop whose code repo has a build that reads its tree: red while
    app.ini says `broken`, in the full test run and under the wrap-up's gate
    alike, where it is the one command that can be red."""

    def _broken(self):
        ini = self.repo_root / "app.ini"
        return ini.exists() and ini.read_text() == "broken\n"

    def _run_sweep_cmd(self, root, component, verb, *args):
        self.sweep_reds = ({(component, "build")} if self._broken()
                           and Path(root) == self.repo_root else set())
        return super()._run_sweep_cmd(root, component, verb, *args)

    def _run_doc_gate(self, ds, *args, older=None, at=None, **kw):
        self.doc_gates = [APP_BUILD in (older or {}) or not self._broken()]
        ran = super()._run_doc_gate(ds, *args, older=older, at=at, **kw)
        if at is not None:
            at["cmd"] = APP_BUILD
        return ran

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.bare_gates = [not self._broken()]
        return super()._doc_gate_exec(argv, log_file, env)


def stops_behind_the_wrap_up(loop):
    """`_commit_report` that a stop meets at the wrap-up's last commit, the
    stage's outcome on record."""
    real = loop._commit_report

    def commit_report(message, *args, **kw):
        if message.endswith("after the wrap-up"):
            raise KeyboardInterrupt
        return real(message, *args, **kw)

    return commit_report


def fixed_after_review(repo, sib, rel, text, at=None):
    """The world's coding, and a finding of its review whose fix phase commits
    `text` to `rel` in the code repo, or in the sibling where `at` is that
    one, behind the full test run."""
    *coding, _ = coded(repo, sib)
    return [*coding, ("code-reviewer", {
                "outcome": "issues", "summary": "gaps",
                "findings": [dict(BLOCKER, target="../Sibling" if at == sib
                                  else PROJECT)]}),
            (*V["exec_done"], committing_in(at or repo, rel, text,
                                            "P3: the gap")),
            V["review_signoff"]]


def test_a_red_a_fix_phase_made_goes_to_the_full_run_before_the_docs():
    """The review's fix phase breaks the build, which no phase gate runs, and
    the wrap-up's gate is the first to build since the full run. The slice did
    that, so it is no flake with a card: the full run is made again on the
    wrap-up's commits, its red has its red phase, and the docs and the test
    agent come after it. A stop right behind the wrap-up changes none of it,
    and the wrap-up runs once."""
    for stop in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            script = [
                *fixed_after_review(repo, sib, "app.ini", "broken\n"),
                (*V["exec_done"], committing_in(repo, "app.ini", "mended\n",
                                                "P4: the build")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))]
            r = BuildingLoop(slice_dir, script, repo_root=repo,
                             wrap_ups=[wraps_up(repo, sib)])
            if stop:
                r._commit_report = stops_behind_the_wrap_up(r)
                assert run_to_exit(r) == 130
                assert load_state(slice_dir)["run_phase"] == "wrap-up"
                r = BuildingLoop(slice_dir, r.script, resume=True,
                                 repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert len(r.wrap_up_sessions) == (0 if stop else 1)
            assert real_log(repo) == ["P4: the build", "B1: the page",
                                      "P3: the gap", "P1: the app", "init"]
            state = load_state(slice_dir)
            [red] = state["wrap_up"]["base_reds"]
            assert (red["cmd"], red["head"]) == (APP_BUILD, sh(
                repo, "log", "-1", "--format=%H", "--grep=^P3:"))
            assert [h["role"] for h in state["history"] if h["role"] in (
                "sweep", "wrap-up", "code-reviewer", "doc-writer",
                "test-agent")] == [
                "sweep", "code-reviewer", "code-reviewer", "wrap-up", "sweep",
                "sweep", "code-reviewer", "doc-writer", "test-agent"]
            [phase] = state["red_phases"].values()
            assert [row["verb"] for row in phase["rows"]] == ["build"]
            assert "red_since" not in state["gate_sweep"]
            # nothing in the report calls it a flake
            store = json.loads((slice_dir / "close-out.json").read_text())
            assert [e["id"] for e in store["entries"]
                    if e["kind"] == "defect"] == ["B1"]
            log = (slice_dir / "log.txt").read_text()
            assert (f"[wrap-up] repo/{PROJECT}'s build is red on "
                    f"{red['head'][:12]}, with repo not as the full test run "
                    "had it — the run is made again before the docs") in log
            assert (f"The wrap-up's gate met repo/{PROJECT} build red without "
                    "the wrap-up's commits, on bases full test run 1 never ran "
                    "on") in json.dumps(state["progress"])


def test_a_red_the_full_run_made_again_does_not_have_was_a_flake():
    """Its entry is written then. A phase that merged in either repo has the
    run made again, since the suite may read the one beside it: in the red's
    repo and in each that moved, the other one's rows standing."""
    for beside in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            r = RealGitLoop(
                slice_dir, [*fixed_after_review(repo, sib, "gap.py",
                                                "gap = 0\n",
                                                at=sib if beside else repo),
                            V["doc_done"],
                            (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page"))],
                doc_gates=[False] * 2, bare_gates=[False])
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == "landed"
            assert state["sweep_runs"] == 2 and "red_phases" not in state
            everywhere = [(str(root), PROJECT, verb) for root in (sib, repo)
                          for verb in gate_commands.SWEEP_VERBS]
            assert r.sweep_calls == everywhere + [
                call for call in everywhere if beside or call[0] == str(repo)]
            assert state["gate_sweep"]["since"] == (
                {} if beside else {str(sib.resolve()): 1})
            assert state["gate_sweep"]["commits"] == {
                str(root): sh(root, "rev-parse", "main")
                for root in (repo, sib)}
            store = json.loads((slice_dir / "close-out.json").read_text())
            [entry] = [e for e in store["entries"] if e["kind"] == "defect"
                       and e["id"] != "B1"]
            assert entry["headline"].startswith(
                f"repo/{PROJECT}'s test was red under the wrap-up's gate, and")
            assert ("Full test run r2, made again after it, was green on it, "
                    "so it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            [red] = state["wrap_up"]["base_reds"]
            assert red["moved"] == [str(sib if beside else repo)]


def test_the_run_made_again_covers_the_reds_repo_where_it_did_not_move():
    """The wrap-up was left out, and the phase that merged since is another
    repo's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(sib): "main"},
                   "gate_sweep": {
                       "run": 1, "results": [], "outcome": "green",
                       "commits": {str(repo): "a1", str(sib): "s1"}}}
        r._sweep_heads = lambda targets: {str(repo): "a1", str(sib): "s2"}
        assert not r._full_run_owed() and r._owed_again_in() is None
        r._owe_full_run({"repo": str(repo), "cmd": APP_TEST, "head": "a1",
                         "moved": [str(sib)]})
        assert r._full_run_owed()
        assert r._owed_again_in() == {str(repo), str(sib)}
        assert (f"[wrap-up] repo/{PROJECT}'s test is red on a1, with Sibling "
                "not as the full test run had it") in log_of(r)


def test_a_red_the_full_run_noted_has_no_run_made_again_over_a_moved_base():
    """It has its entry, and that run would only note it once more: before the
    docs of every slice with a fix phase, in every repo."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        script = [*fixed_after_review(repo, sib, "gap.py", "gap = 0\n"),
                  V["doc_done"],
                  (*V["test_clean"], pushes_the_slice(repo, sib))]
        script[2:2] = [FIXER_UNPLACED] * 2
        r = RealGitLoop(
            slice_dir, script, repo_root=repo, sweep_reds={(PROJECT, "test")},
            wrap_ups=[wraps_up(repo, sib)], doc_gates=[False] * 2,
            bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [red] = state["wrap_up"]["base_reds"]
        assert red["noted"] is True and red["moved"] == [str(repo)]
        assert state["sweep_runs"] == 1
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *(rec["entry"] for rec in state["noted_reds"])}


def test_a_green_the_run_made_again_took_is_said_to_be_that_ones():
    """A phase's gate had run the suite whole on the very tree: the run made
    again passes over it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("backend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        r._note_greens(repo, r._tree_now(repo), [
            (component_argv("backend"), "green", "/p3.log")], "P3 gate r1")
        wu = gate_record(r)
        assert wrap_up_gated(r, wu) is None
        r._wrap_up_decide(wu, "left_out")
        with in_the_split(r):
            assert r._ensure_gate_sweep()["run"] == 2
        assert ("backend", "sweep", None) not in r.selections
        entry, _ = the_one_entry(r.slice_dir)
        assert ("Full test run r2, made again after it, took the green P3 gate "
                "r1 had left on the same tree, so it is a flake, or something "
                "in the environment went wrong since.") in flat(
                    "\n".join(entry["body"]))


def test_a_red_in_a_repo_the_full_run_never_covered_goes_to_that_run():
    """A later phase was the first to touch the repo. The record holds the red
    once, and dies with the run it is on."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("frontend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        del r.state["gate_sweep"]["commits"][str(repo)]
        assert wrap_up_gated(r, wu) is None
        for _ in range(2):
            r._wrap_up_decide(wu, "landed")
        assert r.state["gate_sweep"]["red_since"] == wu["base_reds"]
        assert r._full_run_owed()
        assert not json.loads(
            (r.slice_dir / "close-out.json").read_text())["entries"]


def test_a_primary_gate_timed_out_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 038 (AIWF-176): the gate with the wrap-up's commits ran
    `kc project test` past GATE_TIMEOUT, and the wrap-up was left out on
    that one run. A timeout there is a red: the same tree is gated once
    more, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout", True])
        assert run_to_exit(r) == 0
        assert not (slice_dir / "bailout.json").exists()
        # timed out, then green on the same branch — no run without its
        # commits
        assert r.doc_gate_calls == ["timeout", True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        narration = (slice_dir / "log.txt").read_text()
        assert ("[wrap-up] gate #1 timed out — doc gate `kc project "
                f"test` exceeded {driver_config.GATE_TIMEOUT}s (output in "
                f"{slice_dir / 'doc_gate_r1.log'})") in narration
        assert (f"[wrap-up] `{APP_TEST}` in repo timed out with its commits — "
                "once more on the same tree before anything is concluded") \
            in narration
        assert "is red with its commits" not in narration


def test_a_primary_gate_timed_out_twice_goes_to_the_run_without_its_commits():
    """Timed out on both runs with its commits, the wrap-up goes on as two
    reds do: once more without them, which tells whose red it is."""
    # a timeout and a red, either way round, say that there was one of each
    mixed = "went red and timed out with its commits"
    for gates, went in ((["timeout", "timeout"],
                         "timed out with its commits on two runs"),
                        (["timeout", False], mixed),
                        ([False, "timeout"], mixed)):
        with tempfile.TemporaryDirectory() as tmp:
            r, slice_dir, *_ = left_out_run(
                tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
                f"`{APP_TEST}` in repo {went}, and is green without them "
                "(output in ", "done", doc_gates=gates)
            assert r.doc_gate_calls == gates
            assert (f"[wrap-up] `{APP_TEST}` in repo {went} — once on main "
                    "without them") in (slice_dir / "log.txt").read_text()
            assert (f"(output in {slice_dir / 'doc_gate_r2.log'})"
                    in load_state(slice_dir)["wrap_up"]["reason"])
    # past the time without them too: the base's, and the wrap-up lands
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout"] * 2, bare_gates=["timeout"])
        assert run_to_exit(r) == 0
        assert main_of(r, repo) == ["d1", W1, "m0"]
        [red] = load_state(slice_dir)["wrap_up"]["base_reds"]
        assert red["tests"] is None


def test_a_project_without_a_doc_phase_runs_the_wrap_up_and_lands_it():
    """Or lands nothing of one left out: no doc branch, no doc phase on
    record, and nothing pushed by the driver."""
    for verdict, main in ((WRAP_DONE, [W1, "m0"]),
                          ({"outcome": "blocked", "summary": "no"}, ["m0"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(doc=False))
            plant_waiting(slice_dir)
            script = wrap_script(repo)
            r = ScriptedLoop(slice_dir, [*script[:2], script[3]],
                             repo_root=repo,
                             wrap_ups=[(verdict, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0 and not r.script
            landed = verdict is WRAP_DONE
            assert r.doc_gate_calls == ([True] if landed else [])
            assert main_of(r, repo) == main
            assert DOCS not in r.fake_git.refs[str(repo)]
            assert not pushes(r)
            state = load_state(slice_dir)
            assert "doc_phase" not in state
            outcome = "landed" if landed else "left_out"
            assert state["wrap_up"]["outcome"] == outcome
            assert state["run_phase"] == "done"
            report = " ".join((slice_dir / "close-out-record.md").read_text()
                              .split())
            header = report[report.index("Run:"):report.index("## ")]
            assert f"wrap-up {outcome.replace('_', ' ')}" in header
            assert "doc phase" not in header


def test_a_held_repo_gets_no_wrap_up_branch_and_is_named_in_the_prompt():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
        assert run_to_exit(r) == 0
        assert not [c for root, c in r.fake_git.calls
                    if str(root) == str(sib) and c[:3] == ("checkout", "-b",
                                                           WRAP)]
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert ("- The plan holds these repos (`## Push holds`): they are not "
                "yours to\n  change, and the driver cut no branch in them:\n"
                "  - ../Sibling — a push deploys dev and prd together\n") \
            in prompt
        assert "yours to push" not in prompt
        assert f"  - {sib} — branch" not in prompt
        assert list(load_state(slice_dir)["wrap_up"]["repos"]) == [str(repo)]
        assert main_of(r, repo) == ["d1", W1, "m0"]


def test_a_resume_into_the_wrap_up_starts_it_again_from_a_clean_slate():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)

        def interrupted(loop):
            loop.fake_git.dirty_roots[str(repo)] = " M half-done.py"
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(
                             repo, sib, then=interrupted))])
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
        assert state["wrap_up"]["store"] == "spec1"
        assert not close_out_worklist.worklist(slice_dir), "the attempt struck B1"

        r2 = ScriptedLoop(slice_dir, r.script, resume=True, repo_root=repo,
                          wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        r2.fake_git.parents.pop(W1)
        r2.fake_git.parents.pop(SW1)
        assert run_to_exit(r2) == 0
        g = r2.fake_git
        calls = [(str(root), c) for root, c in g.calls]
        # the tree it left put back, its changes discarded, its branches
        # deleted before they are cut again
        first_cut = calls.index((str(repo), ("checkout", "-b", WRAP, "m0")))
        assert calls.index((str(repo), ("reset", "--hard", "HEAD"))) < first_cut
        assert calls.index((str(repo), ("branch", "-D", WRAP))) < first_cut
        assert calls.index((str(sib), ("branch", "-D", WRAP))) < first_cut
        # the store back to where it stood: B1 waits again, and the second
        # dispatch is told so
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert any("back to where it stood before the wrap-up (spec1)" in m
                   for m in g.specs_commits)
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_resume_past_the_wrap_up_never_dispatches_it():
    """Once a run, whatever became of it, though an entry of its waits."""
    docs, landing, done = (doc_run(), doc_run("landing", phases=["1"],
                                              heads={}),
                           doc_run("done", phases=["1"]))
    for run_phase, ds, outcome in (("docs", docs, "left_out"),
                                   ("docs", landing, "landed"),
                                   ("delivery", done, "left_out"),
                                   ("test", done, "skipped")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First", PROJECT,
                                                       True)])
            plant_waiting(slice_dir)
            (slice_dir / "state.json").write_text(json.dumps(merged_state(
                repo, run_phase, doc_phase=ds, wrap_up={
                    "outcome": outcome, "reason": None, "session": None,
                    "entries": ["B1"], "store": None, "repos": {}})))
            r = ScriptedLoop(slice_dir, TAIL if ds is docs else TAIL[1:],
                             resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert not r.wrap_up_sessions, run_phase
            assert close_out_worklist.worklist(slice_dir), "B1 still waits"
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == outcome
            assert state["doc_phase"]["stage"] == "done"


# -- the tail over real git -----------------------------------------------------
#
# What reaches which base from the wrap-up to Acceptance, what each session
# is handed of it, and what a stop leaves: the code repo and a sibling, each
# with an origin.

def committing_in(root, rel, text, subject, *also):
    """A step's effect: a commit in `root`, on the branch checked out there,
    then each of `also`, called with the loop."""
    def effect(loop):
        (Path(root) / rel).parent.mkdir(exist_ok=True)
        commit_file(root, rel, text, subject)
        for step in also:
            step(loop)
    return effect


def documents(*edits, also=()):
    """A doc-writer's step: a commit per edit, (root, rel, text, subject),
    each reported in its verdict; then each of `also`, called with the
    loop."""
    verdict = {**V["doc_done"][1], "commits": []}

    def effect(loop):
        for root, *edit in edits:  # noqa: F402
            committing_in(root, *edit)(loop)
            verdict["commits"] += reported(root, sh(root, "rev-parse", "HEAD"))
        for step in also:
            step(loop)
    return "doc-writer", verdict, effect


def coded(repo, sib):
    """The world's two phases and their review."""
    return [(*V["exec_done"], committing_in(repo, "app.py", "app = 2\n",
                                            "P1: the app")),
            (*V["exec_done"], committing_in(sib, "chart.yaml", "chart: 2\n",
                                            "P2: the chart")),
            V["review_signoff"]]


def pushes_the_slice(*roots):
    """The test agent's effect: each repo's base on its origin, its criteria
    ruled."""
    def effect(loop):
        for root in roots:
            sh(root, "push", "-q")
        records_verdicts(loop)
    return effect


def reworded(slice_dir):
    """The wrap-up's: the criterion worded as the plan has it."""
    path = slice_dir / "verification.json"
    path.write_text(path.read_text().replace("says 5", "says 6"))


def wraps_up(repo, sib, *also):
    """The wrap-up's session in the world: B1 fixed in each repo and struck,
    the criterion reworded, then each of `also`."""
    def effect(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up")
        reworded(loop.slice_dir)
        for step in also:
            step(loop)
    return (WRAP_DONE, committing_in(
        repo, "app.py", "app = 3\n", "B1: the page", committing_in(
            sib, "chart.yaml", "chart: 3\n", "B1: the chart", effect)))


def criterion(slice_dir):
    [item] = json.loads(
        (slice_dir / "verification.json").read_text())["items"]
    return item["description"]


def killed_between_merges(slice_dir, repo, sib):
    """The world's run up to a stop with the wrap-up merged in the code repo
    and not yet in the sibling."""
    r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                    wrap_ups=[wraps_up(repo, sib)])
    real = r.git

    def git(*args, root=None, check=True):
        if args[:1] == ("merge",) and WRAP in args and root == sib:
            raise KeyboardInterrupt
        return real(*args, root=root, check=check)

    r.git = git
    assert run_to_exit(r) == 130


def test_the_docs_run_again_for_what_merges_after_them():
    """The first run is handed every phase and the wrap-up's commits; the one
    behind a phase the acceptance round appended, that phase alone, with the
    commits of the run before it as context. The docs land locally each time,
    and the test agent finds the whole slice unpushed. No review reads the
    wrap-up's commits, and no line says that one owed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        behind = []

        def tests(loop):
            behind.append([sh(root, "rev-list", "--count",
                              "origin/main..main") for root in (repo, sib)])

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib),
            documents((repo, "docs/app.md", "the app\n", "docs: the app"),
                      (sib, "docs/chart.md", "the chart\n",
                       "docs: the chart"),
                      (specs, "app.md", "ruled\n", "docs: the decision")),
            ("test-agent", {"outcome": "findings", "summary": "a gap",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "The gap")(loop))),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        # each commit on its base in the order the run made it, and nothing
        # on an origin until the test agent put it there
        assert real_log(repo) == [
            "docs: the gap", "P3: the gap", "docs: the app", "B1: the page",
            "P1: the app", "init"]
        assert real_log(sib) == ["docs: the chart", "B1: the chart",
                                 "P2: the chart", "init"]
        assert behind == [["3", "3"], ["2", "0"]]
        assert sh(repo, "branch", "--list", DOCS) == ""

        # the first run's files: the phases, and the wrap-up closing each
        docs = slice_dir / "doc_phase"
        fixed = {root: sh(root, "log", "--format=%H", "--grep=^B1:")
                 for root in (repo, sib)}
        for root, phase in ((repo, "P1"), (sib, "P2")):
            text = (docs / f"{root.name}.diff").read_text()
            assert [line.partition(": git diff")[0]
                    for line in text.splitlines()
                    if line.startswith((f"{root} — ", "commit "))] == [
                f"{root} — {phase}", f"{root} — {OWN}",
                f"commit {fixed[root][:12]}, made by the wrap-up"]
        first, second = (p for role, p in r.prompts if role == "doc-writer")
        assert f"; wrap-up {fixed[repo][:12]}: " in first
        assert first.startswith("The phases of slice 074_test_slice are "
                                "merged and reviewed, and nothing of it\n")
        assert "docs were written before" not in first
        # the second's, beside them: P3 and nothing else
        assert sorted(p.name for p in (docs / "r2").iterdir()) == ["repo.diff"]
        text = (docs / "r2" / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P3: git diff ") and "gap = 0" in text
        assert OWN not in text and "app = 3" not in text
        assert (docs / ".gitignore").read_text() == "*\n"
        assert second.startswith("Phases of slice 074_test_slice merged after "
                                 "its docs were written, and are\nreviewed.")
        words = {repo: "app", sib: "chart", specs: "decision"}
        made = {root: sh(root, "log", "-1", "--format=%H",
                         f"--grep=^docs: the {word}")
                for root, word in words.items()}
        assert "this run is for P3, merged\n  since. " in second
        rows = "\n".join(f"  - {root}: {made[root][:12]} docs: the {word}"
                         for root, word in words.items())
        assert f"It committed:\n{rows}\n- The slice's shipped work" in second
        assert ("bring it up to date in every repo it committed in, as in one "
                "a diff row names") in flat(second)
        assert str(docs / "r2" / "repo.diff") in second
        assert f"{slice_dir / 'doc_phase_result.json'}." in first
        assert f"{slice_dir / 'doc_phase_result_r2.json'}." in second

        state = load_state(slice_dir)
        ds = state["doc_phase"]
        assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["3"])
        [before] = ds["earlier"]
        assert (before["run"], before["phases"]) == (1, ["1", "2"])
        assert before["commits"] == [{"repo": str(root), "sha": made[root]}
                                     for root in words]
        assert [c["sha"] for c in ds["commits"]] == [
            sh(repo, "log", "-1", "--format=%H", "--grep=^docs: the gap")]
        assert [(rec["role"], rec["commits"])
                for rec in state["base_dispatches"]] == [
            ("wrap-up", [{"repo": str(root), "sha": fixed[root]}
                         for root in (repo, sib)]),
            ("test-agent", []), ("test-agent", [])]
        # the wrap-up's commits are in no review's files, and named nowhere
        assert "made by the wrap-up" not in review_diff(slice_dir, 2)
        assert OWN_LINE not in flat(reviews_of(r)[1])
        assert unread_lines(slice_dir) == []
        assert criterion(slice_dir) == "The page says 6."


def test_a_phase_that_landed_nothing_has_the_docs_run_no_second_time():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             lambda loop: (pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "Nothing to change")(loop))),
            V["exec_done"], V["review_signoff"], V["test_clean"]],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        landed = state["phases"]["3"]["landed"]
        assert landed["base"] == landed["head"]
        assert state["doc_phase"]["run"] == 1


def test_a_run_of_the_docs_is_credited_with_the_commits_it_reported():
    """Another session commits to the shared sibling while the docs are
    written: the next run is told of the writer's own commits alone. A
    verdict with no list credits what the doc branch held and nothing else,
    and the log says so; an entry that names no commit is logged too."""
    for lists in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def elsewhere(loop, sib=sib):
                commit_file(sib, "other.txt", "theirs\n", "another session's")

            role, verdict, effect = documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[elsewhere])
            verdict["commits"].append({"repo": str(sib), "sha": "HEAD"})
            r = RealGitLoop(slice_dir, [
                *(step[:2] for step in coded(repo, sib)),
                (role, verdict if lists else V["doc_done"][1], effect),
                ("test-agent", {"outcome": "findings", "summary": "a gap",
                                "commits": []}, append_phase("3", "The gap")),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0 and not r.script
            assert "another session's" in real_log(sib)
            [before] = load_state(slice_dir)["doc_phase"]["earlier"]
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in before["commits"]] == [
                "docs: the app", *(["docs: the chart"] if lists else [])]
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            assert "another session's" not in second
            log = (slice_dir / "log.txt").read_text()
            if lists:
                assert ('the doc-writer reported {"repo": "' + str(sib)
                        + '", "sha": "HEAD"} — unreadable') in log
            else:
                assert ("doc phase: the doc-writer's verdict reported no "
                        "`commits` list — any commit it made outside "
                        f"{repo} is credited to nobody") in log


def test_a_question_in_the_docs_keeps_what_the_writer_committed_elsewhere():
    """Its doc branch is cut anew for the writer after the answer, so what it
    held there is nobody's. Its commit on the sibling's base stands."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                            push=False))
        asks_first = documents(
            (repo, "docs/app.md", "half\n", "docs: half the app"),
            (sib, "docs/chart.md", "the chart\n", "docs: the chart"))
        asks_first[1].update(outcome="question", summary="Which page?")
        r = RealGitLoop(slice_dir, [*coded(repo, sib), asks_first],
                        repo_root=repo)
        assert run_to_exit(r) == 4
        r2 = RealGitLoop(slice_dir, [documents(), VERDICT_TAIL[1]],
                         resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert load_state(slice_dir)["doc_phase"]["commits"] == reported(
            sib, sh(sib, "rev-parse", "HEAD"))


def test_a_kill_around_the_docs_merge_keeps_their_commits_on_record():
    """Merged, the branch has no range left to read them off; not yet merged,
    they are read again and on record once. Nor does the resume hold the
    writer to a sibling that went dirty over the stop: it had left that one
    clean."""
    for at, merged in ((("branch", "-D", DOCS), True),
                       (("merge", "--ff-only", DOCS), False)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            # the doc branch says what it holds, reported or not
            r = RealGitLoop(slice_dir, [*coded(repo, sib), documents(
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[committing_in(repo, "docs/app.md", "the app\n",
                                    "docs: the app")])], repo_root=repo)

            def git(*args, root=None, check=True, real=r.git, at=at):
                if args == at:
                    raise KeyboardInterrupt
                return real(*args, root=root, check=check)

            r.git = git
            assert run_to_exit(r) == 130
            assert (real_log(repo)[0] == "docs: the app") == merged
            (sib / "chart.yaml").write_text("by hand\n")
            r2 = RealGitLoop(slice_dir, [
                (*V["test_clean"], pushes_the_slice(repo, sib))], resume=True,
                repo_root=repo)
            assert run_to_exit(r2) == 0 and not r2.script
            assert real_log(repo)[0] == "docs: the app"
            assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                    for c in load_state(slice_dir)["doc_phase"]["commits"]] \
                == ["docs: the app", "docs: the chart"]


def test_a_phase_with_commits_in_its_ledger_alone_has_the_docs_run_again():
    """P3 lands nothing in its Target, and its `Review:` file gains a line
    for a commit in the sibling: the run after it holds that commit. So does
    a line naming two, which the driver cannot tell apart and found in the
    sibling's base itself. P4 landed nothing and added no line: no run is owed
    it, and none is handed it."""
    for twice in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            ledger = specs / "ledger.md"

            def adds(pid, title, ledger=ledger):
                def effect(loop):
                    append_phase(pid, title)(loop)
                    loop.plan_path.write_text(loop.plan_path.read_text()
                                              + f"\nReview: {ledger}\n")
                return effect

            def corrects(loop, sib=sib, specs=specs, ledger=ledger,
                         twice=twice):
                shas = []
                for n in range(2 if twice else 1):
                    commit_file(sib, "runbook.md", f"restart: {n}\n",
                                "P3: the runbook")
                    shas.append(sh(sib, "rev-parse", "HEAD"))
                commit_file(specs, "ledger.md",
                            f"- `{sib}` {' '.join(shas)}\n", "ledger")

            finds = ("test-agent", {"outcome": "findings", "summary": "a gap",
                                    "commits": []})
            r = RealGitLoop(slice_dir, [
                *coded(repo, sib), V["doc_done"],
                (*finds, adds("3", "The runbook")),
                (*V["exec_done"], corrects), V["review_signoff"],
                V["doc_done"], (*finds, adds("4", "Nothing to change")),
                V["exec_done"], V["review_signoff"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            for pid in ("3", "4"):
                landed = state["phases"][pid]["landed"]
                assert landed["base"] == landed["head"]
            ds = state["doc_phase"]
            assert (ds["run"], ds["phases"]) == (2, ["3"])
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            path = slice_dir / "doc_phase" / "r2" / "Sibling.diff"
            if twice:
                assert path.read_text().count("NO VERDICT NAMES") == 2
                assert "names more than one commit" not in second
            else:
                assert path.read_text().startswith(
                    f"{sib} — P3, ledger {ledger}: git diff ")
                assert f"- {sib}: {path} (P3 ledger " in second


def documented(tmp, leaves, before=None, shared=False):
    """The world with nothing for the wrap-up, `test_phase` off and no push,
    and a doc-writer that ends by doing `leaves` to the sibling; `before` is
    done to it as the review ends. Returns (slice, code repo, sibling, `go`),
    where `go` runs it, or resumes it over `script`, and returns the loop, its
    exit code and the nudges it sent, each of which only does `hears`."""
    slice_dir, repo, sib, _ = tail_world(tmp, config=rc(test=False,
                                                        push=False))
    close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
    [*phases, review] = coded(repo, sib)
    if shared:   # its phase works in a worktree, not where `coded` commits
        phases = [step[:2] for step in phases]
    if before:
        review = (*review, lambda loop: before(sib))

    def go(script=None, hears=None, **kw):
        r = RealGitLoop(slice_dir, [
            *phases, review, documents(
                (repo, "docs/app.md", "the app\n", "docs: the app"),
                (sib, "docs/chart.md", "the chart\n", "docs: the chart"),
                also=[lambda loop: leaves(sib)]), VERDICT_TAIL[1]]
            if script is None else script, repo_root=repo, **kw)
        nudges = []

        def nudge(prompt, cwd, session, label, role, **kw):
            nudges.append((prompt, Path(cwd), session, role))
            if hears:
                hears(r)

        r._nudge = nudge
        with patched(kc_environment, shared_repo_dirs=lambda: (
                {sib.resolve()} if shared else set())):
            return r, run_to_exit(r), nudges

    return slice_dir, repo, sib, go


def half_a_page(root):
    (root / "chart.yaml").write_text("chart: 2 # half a page\n")


def test_a_sibling_the_doc_writer_left_dirty_is_put_to_it_and_then_stops_the_run():
    """One commit nudge, whose commit is the run's like any other the
    verdict reports. Still dirty after it, the run stops before the docs
    land, and the resume lands them with no second writer."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)

        def commits_it(loop):
            sh(sib, "commit", "-qam", "docs: the leftover")
            loop._doc_verdict_path(1).write_text(json.dumps({
                **V["doc_done"][1], "commits": reported(
                    sib, *sh(sib, "log", "-2", "--reverse",
                             "--format=%H").split())}))

        r, code, [(prompt, cwd, session, role)] = go(hears=commits_it)
        assert code == 0 and not r.script
        assert (cwd, session, role) == (sib, "sess-test", "doc-writer")
        assert f"uncommitted changes in the working tree {sib}." in prompt
        assert real_log(sib)[0] == "docs: the leftover"
        assert [sh(c["repo"], "log", "-1", "--format=%s", c["sha"])
                for c in load_state(slice_dir)["doc_phase"]["commits"]] == [
            "docs: the app", "docs: the chart", "docs: the leftover"]

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, half_a_page)
        _, code, nudges = go()
        assert code == 3 and len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"doc-writer left uncommitted changes in {sib} after a commit "
                "nudge") in bail["details"]
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "chart.yaml")
        r, code, nudges = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0 and not nudges
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_the_doc_writer_left_on_a_branch_of_its_own_stops_the_run():
    """The commit there would go out with no push. Taken into the base, the
    resume lands the docs."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more of the chart")

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(tmp, branches)
        _, code, nudges = go()
        assert code == 3 and not nudges
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert (f"the doc-writer left {sib} on docs-of-mine, not main"
                in bail["details"])
        assert "docs: the app" not in real_log(repo)
        sh(sib, "checkout", "-q", "main")
        sh(sib, "merge", "-q", "--ff-only", "docs-of-mine")
        r, code, _ = go(VERDICT_TAIL[1:], resume=True)
        assert code == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert real_log(repo)[0] == "docs: the app"
        assert real_log(sib)[0] == "docs: more of the chart"


def ends_with(repos, *steps):
    """What a doc-writer of `documented` ends by doing in the code repo: each
    of `steps`, a git command's words, or a (file, subject) it commits."""
    def leaves(_):
        for step in steps:
            if isinstance(step, tuple):
                commit_file(repos[0], step[0], "more\n", step[1])
            else:
                sh(repos[0], *step.split())
    return leaves


def test_a_doc_writer_that_ends_off_its_branch_with_all_of_it_out_stops_nothing():
    """Back on the base, detached at its branch's tip, or with it merged into
    the base: all it committed is on a branch that goes out."""
    for steps in (["checkout -q main"], ["checkout -q --detach"],
                  ["checkout -qb docs-of-mine"],
                  ["checkout -q main", f"merge -q {DOCS}",
                   f"branch -qD {DOCS}"]):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            repos = []
            slice_dir, repo, sib, go = documented(tmp, ends_with(repos, *steps))
            repos.append(repo)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges, steps
            assert real_log(repo) == ["docs: the app", "P1: the app", "init"]
            assert sh(repo, "branch", "--show-current") == "main"


def test_a_doc_writer_that_ends_off_its_branch_with_a_commit_there_stops_the_run():
    """In the primary repo the driver lands the doc branch and no other. The
    resume looks again, and stops again until the commit is on that branch, a
    pick of it too, or the branch that has it is gone."""
    more = ("more.md", "docs: more of the app")
    for steps, on, said in (
            (["checkout -qb docs-of-mine", more], "docs-of-mine", ""),
            (["checkout -qb phase/074-docs-2", more], "phase/074-docs-2", ""),
            (["checkout -q --detach", more], "aside/074-docs",
             "a detached head, now the branch ")):
        for settles, landed in (
                (lambda repo, on: sh(repo, "branch", "-f", DOCS, on), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", DOCS),
                                   sh(repo, "cherry-pick", on)), True),
                (lambda repo, on: (sh(repo, "checkout", "-q", "main"),
                                   sh(repo, "branch", "-D", on)), False)):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                repos = []
                slice_dir, repo, sib, go = documented(
                    tmp, ends_with(repos, *steps))
                repos.append(repo)
                _, code, nudges = go()
                sha = sh(repo, "rev-parse", on)
                for again in (False, True):
                    if again:
                        r, code, nudges = go([], resume=True)
                        assert not r.spawned
                    assert code == 3 and not nudges
                    bail = json.loads((slice_dir / "bailout.json").read_text())
                    assert bail["reason"] == "protocol_failure"
                    assert (f"left {repo} on {said}{on}, not {DOCS}, "
                            f"and 1 commit(s) there are on neither {DOCS} nor "
                            f"main: {sha[:12]}.") in bail["details"]
                    assert real_log(repo) == ["P1: the app", "init"]
                settles(repo, on)
                r, code, _ = go(VERDICT_TAIL[1:], resume=True)
                assert code == 0 and not r.script
                assert real_log(repo) == [
                    *(["docs: more of the app"] if landed else []),
                    "docs: the app", "P1: the app", "init"]


def test_a_doc_writer_that_renamed_its_branch_stops_the_run():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repos = []
        slice_dir, repo, sib, go = documented(
            tmp, ends_with(repos, "branch -m docs/app-pages"))
        repos.append(repo)
        for kw in ({}, {"script": [], "resume": True}):
            assert go(**kw)[1] == 3
            details = json.loads(
                (slice_dir / "bailout.json").read_text())["details"]
            assert f"on docs/app-pages, not {DOCS}, which is gone" in details
            assert f"Name docs/app-pages {DOCS} again" in details
        sh(repo, "branch", "-m", DOCS)
        assert go(VERDICT_TAIL[1:], resume=True)[1] == 0
        assert real_log(repo)[0] == "docs: the app"


def test_a_sibling_left_off_its_base_with_nothing_there_is_put_back_on_it():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, go = documented(
            tmp, lambda root: sh(root, "checkout", "-qb", "docs-of-mine"))
        r, code, _ = go()
        assert code == 0 and not r.script
        assert sh(sib, "branch", "--show-current") == "main"
        assert real_log(sib)[0] == "docs: the chart"


def test_a_repo_a_phase_brought_in_over_a_stop_in_the_docs_is_looked_at():
    """The next writer is held to it as to the others: what it leaves there is
    put to it, and a commit off the base stops the run."""
    def branches(root):
        sh(root, "checkout", "-qb", "docs-of-mine")
        commit_file(root, "more.md", "more\n", "docs: more")

    for leaves, nudged, code in ((half_a_page, 1, 3), (branches, 0, 3)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, lambda root: None)
            infra = make_sibling(tmp, "Infra")
            shutil.rmtree(infra / ".git")
            (infra / "chart.yaml").write_text("chart: 1\n")
            sh(infra, "init", "-q", "-b", "main")
            sh(infra, "add", "-A")
            sh(infra, "commit", "-qm", "init")
            [*phases, review] = coded(repo, sib)
            r, ended, _ = go([*phases, review, (
                "doc-writer", {"outcome": "question", "summary": "which?"})])
            assert ended == 4
            append_phase("3", "Added over the stop", "../Infra")(r)
            r, ended, nudges = go([
                (*V["exec_done"], committing_in(infra, "gap.tf", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"],
                (*V["doc_done"], lambda loop, leaves=leaves, infra=infra:
                 leaves(infra))], resume=True)
            assert (ended, len(nudges)) == (code, nudged), leaves
            assert str(infra) in json.loads(
                (slice_dir / "bailout.json").read_text())["details"]


def test_docs_switched_off_over_a_stop_leave_the_primary_on_its_base():
    """What Delivery gates and pushes. Docs that waited to land do land; of an
    interrupted writer's, which none will write again, nothing is lost."""
    for stage in ("writer", "landing"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, half_a_page)
            if stage == "landing":
                assert go()[1] == 3
                sh(sib, "checkout", "-q", "chart.yaml")
            else:
                stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
                (slice_dir / "plan.md").write_text(
                    (slice_dir / "plan.md").read_text().partition("### P3")[0])
            commit_file(repo, ".aiworkflowrc",
                        rc(test=False, doc=False, push=False), "docs: off")
            r, code, _ = go(VERDICT_TAIL[1:], resume=True)
            assert code == 0 and not r.script
            assert sh(repo, "branch", "--show-current") == "main"
            assert not sh(repo, "branch", "--list", DOCS)
            if stage == "landing":
                assert real_log(repo) == ["docs: the app", "docs: off",
                                          "P1: the app", "init"]
                assert put_asides(slice_dir) == ([], [])
            else:
                assert real_log(repo) == ["P1: the app", "init"]
                [row], [event] = put_asides(slice_dir)
                assert [c["subject"] for c in row["commits"]] == [
                    "docs: the app", "docs: off"]
            assert not load_state(slice_dir)["in_flight"]


def test_a_sibling_that_was_unsettled_before_the_docs_is_not_the_writers():
    """Nor is a shared one: its tree is every session's."""
    def branches(root):
        sh(root, "checkout", "-qb", "by-hand")

    for before, leaves, shared in (
            (half_a_page, lambda root: None, False),
            (branches, lambda root: None, False),
            (None, half_a_page, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, go = documented(tmp, leaves, before, shared)
            r, code, nudges = go()
            assert code == 0 and not r.script and not nudges
            assert real_log(repo)[0] == "docs: the app"


def stopped_in_the_docs(slice_dir, repo, sib, session, *left,
                        target=PROJECT):
    """The world's run up to a stop in its doc-writer, whose session has
    committed a page and left what `left`, called with the loop, does; then
    the phase P3 on `target`, added over the stop."""
    def stops(loop):
        raise KeyboardInterrupt

    r = RealGitLoop(slice_dir, [
        *coded(repo, sib),
        (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                       "docs: the app", *left, stops))],
        repo_root=repo)
    assert run_to_exit(r) == 130
    assert sh(repo, "branch", "--show-current") == DOCS
    with_state(slice_dir, in_flight={
        "phase": None, "role": "doc-writer", "round": 1,
        "verdict_path": str(slice_dir / "doc_phase_result.json"),
        "session": session, "started_at": "t"})
    append_phase("3", "Added over the stop", target)(r)


def test_docs_a_stop_interrupted_land_before_a_phase_it_added_runs():
    """The reattached writer finishes and commits what it had begun, so none
    of it is in that phase's commit, which the docs' next run is for."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, "sess-crashed",
            lambda loop: (repo / "docs" / "half.md").write_text("half\n"))
        r = RealGitLoop(slice_dir, [
            (*V["doc_done"], lambda loop: commit_file(
                repo, "docs/half.md", "whole\n", "docs: the rest")),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: the gap", "P3: the gap",
                                  "docs: the rest", "docs: the app",
                                  "P1: the app", "init"]
        ds = load_state(slice_dir)["doc_phase"]
        [before] = ds["earlier"]
        assert (before["phases"], ds["phases"]) == (["1", "2"], ["3"])
        assert [[sh(repo, "log", "-1", "--format=%s", c["sha"])
                 for c in run["commits"]] for run in (before, ds)] == [
            ["docs: the app", "docs: the rest"], ["docs: the gap"]]


def test_a_doc_writer_with_nothing_to_finish_leaves_nothing_to_a_phase():
    """A new page, and one it had committed and was editing: its round starts
    afresh behind the phase the stop added, which finds the code repo clean
    and off the doc branch, one on the sibling too. What the round left goes
    with the branch."""
    for page, target in (("half.md", PROJECT), ("app.md", PROJECT),
                         ("half.md", "../Sibling")):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, None,
                lambda loop, repo=repo, page=page: (
                    repo / "docs" / page).write_text("half\n"),
                target=target)
            where, on = ((repo, "phase/074-P3") if target == PROJECT
                         else (sib, "main"))
            found = []

            def codes(loop, repo=repo, where=where, found=found):
                found.append((sh(repo, "status", "--porcelain"),
                              (repo / "docs").exists(),
                              sh(repo, "branch", "--show-current")))
                commit_file(where, "gap.py", "gap = 0\n", "P3: the gap")

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], codes), V["review_signoff"],
                (*V["doc_done"], committing_in(
                    repo, "docs/app.md", "the app\n", "docs: all of it")),
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert found == [("", False, on)]
            assert real_log(repo) == [
                "docs: all of it", *(["P3: the gap"] if where == repo else []),
                "P1: the app", "init"]
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["phases"]) == (1, ["1", "2", "3"])
            rows, [event] = put_asides(slice_dir)       # and asks nobody
            assert all(row["cut"] for row in rows)
            assert any("half" in "".join(
                path.read_text() for path in (slice_dir / "set-aside").rglob("*")
                if path.is_file()) for _ in rows)
            assert close_out_routes.route(event)[0] == "record"


def halted_before(tmp, slice_dir, repo, sib, over_the_halt, step="docs",
                  **resumed):
    """The world run up to Pilot's halt, which stands before the doc-writer's
    session, or the wrap-up's; `over_the_halt` done; then the resume, to its
    end. Its loop."""
    with halt_file(tmp) as halt:
        [*phases, review] = coded(repo, sib)
        if step == "docs":
            close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="the test")
        r = SpawningRealLoop(slice_dir, [*phases, (
            *review, raises_the_halt(halt))], repo_root=repo)
        assert run_real(r) == 7
        assert sh(repo, "branch", "--show-current") == {
            "docs": DOCS, "wrap-up": WRAP}[step]
        over_the_halt(r)
        halt.unlink()
        r2 = SpawningRealLoop(slice_dir, [
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: the app")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, **resumed)
        assert run_real(r2) == 0 and not r2.script
        return r2


def test_what_was_done_by_hand_over_a_halt_before_the_docs_is_kept():
    """No writer had begun, so a commit made on the doc branch the tree stood
    on goes out with the slice. An edit is set aside, in the sibling too, and
    not put to the writer as its own; the report asks the operator about it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            repo, "hotfix.py", "by = 'hand'\n", "a hotfix by hand"))
        assert real_log(repo) == ["docs: the app", "a hotfix by hand",
                                  "P1: the app", "init"]
        assert put_asides(slice_dir) == ([], [])

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def edits(loop):
            (repo / "app.py").write_text("app = 2\nby = 'hand'\n")
            (repo / "new.py").write_text("by = 'hand'\n")
            (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

        r = halted_before(tmp, slice_dir, repo, sib, edits)
        for root, page in ((repo, "docs: the app"), (sib, "P2: the chart")):
            assert real_log(root)[0] == page
            assert not sh(root, "status", "--porcelain")
        rows, [event] = put_asides(slice_dir)
        assert [(row["step"], row["repo"], row["files"]) for row in rows] == [
            ("stop", str(sib), 0), ("stop", str(repo), 1)]
        aside = slice_dir / "set-aside"
        assert "+by = 'hand'" in (aside / "stop-repo.patch").read_text()
        assert (aside / "stop-repo-untracked" / "new.py").exists()
        assert "+chart: 2 # by hand" in (
            aside / "stop-Sibling.patch").read_text()
        body = "\n".join(event["body"])
        assert event["headline"] == (
            "Work in Sibling and repo that the run cannot tell for its own "
            "was put aside")
        for said in (str(repo), "`set-aside/stop-repo.patch`", str(sib),
                     "`set-aside/stop-Sibling.patch`"):
            assert said in body
        assert event["headline"] in (slice_dir / "close-out.md").read_text()
        writer = next(p for role, p in r.prompts if role == "doc-writer")
        assert "aside" not in writer


def test_what_was_committed_by_hand_over_a_stop_in_the_docs_is_kept():
    """On top of the interrupted writer's page, which no verdict lists: the
    branch the two keep is named in the log and in the report, for the operator,
    and it is no loss of the run's own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(repo, "aside/074-docs")[0] == "by hand"
        [row], [event] = put_asides(slice_dir)
        assert [c["subject"] for c in row["commits"]] == [
            "docs: the app", "by hand"]
        assert close_out_routes.route(event)[0] == "operator:risk"
        said = "\n".join(event["body"])
        assert "`aside/074-docs`" in said and f"`{sha[:12]}` by hand" in said
        assert "aside/074-docs" in (slice_dir / "log.txt").read_text()


def test_work_on_the_base_over_a_stop_in_the_docs_stays_off_the_doc_branch():
    """Somebody who went back to the base over the stop: what they committed
    there stays there, the doc branch alone is cut anew, and an edit they left
    is theirs, not the next writer's to commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None, target="../Sibling")
        sh(repo, "checkout", "-q", "main")
        commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 2  # an experiment\n")
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(sib, "gap.yaml", "gap: 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/app.md", "the app\n",
                                           "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "by hand", "P1: the app",
                                  "init"]
        rows, _ = put_asides(slice_dir)
        [page] = [row for row in rows if "branch" in row]
        assert page["cut"] and page["branch"] == "aside/074-docs"
        [row] = [row for row in rows if "patch" in row]
        assert "an experiment" in Path(row["patch"]).read_text()


def test_a_phase_stopped_behind_the_docs_keeps_its_tree():
    """The docs start over once their phase is done, and are no reason to
    touch the tree its interrupted session goes back to."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, None)

        def stops(loop):
            (repo / "app.py").write_text("half = 'done'\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, [(*V["exec_done"], stops)], resume=True,
                        repo_root=repo)
        assert run_to_exit(r) == 130
        with_state(slice_dir, in_flight={
            "phase": "3", "role": "code-writer", "round": 1,
            "verdict_path": str(slice_dir / "phases" / "P3"
                                / "executor_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"})
        found = []

        def finishes(loop):
            found.append((repo / "app.py").read_text())
            sh(repo, "commit", "-qam", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], finishes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert r.spawned[0][4] == "sess-crashed"
        assert found == ["half = 'done'\n"]
        [page], _ = put_asides(slice_dir)       # its commit, and no edit
        assert page["cut"] and page["branch"] == "aside/074-docs"


def test_a_doc_writers_half_page_in_a_sibling_is_set_aside():
    """The writer timed out with one there, and the stop added a phase in that
    repo: neither its writer nor the next doc-writer is left to commit it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(
            slice_dir, repo, sib, None,
            lambda loop: half_a_page(sib), target="../Sibling")
        found = []

        def codes(loop):
            found.append(sh(sib, "status", "--porcelain"))
            commit_file(sib, "gap.yaml", "gap: 0\n", "P3: the gap")

        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], codes), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        r._nudge = None     # nobody is asked to commit it
        assert run_to_exit(r) == 0 and not r.script
        assert found == [""]
        assert real_log(sib) == ["P3: the gap", "P2: the chart", "init"]
        [page, row], [event] = put_asides(slice_dir)
        assert (page["repo"], page["cut"]) == (str(repo), True)
        assert (row["repo"], row["step"]) == (str(sib), "docs")
        assert "half a page" in Path(row["patch"]).read_text()


def test_what_was_done_by_hand_over_a_stop_in_the_wrap_up_is_kept():
    """In each repo it had branched. Its own commit and its own half edit are
    kept too, as the stage starts over, and nobody is asked about a repo that
    holds those alone."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (sib / "chart.yaml").write_text("chart: half\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 3  # an experiment\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert real_log(repo, "aside/074-wrap-up")[0] == "by hand"
        rows, [event] = put_asides(slice_dir)
        assert close_out_routes.route(event)[0] == "operator:risk"
        theirs = [row for row in rows if not row.get("cut")]
        assert {row["repo"] for row in theirs} == {str(repo)}
        [made] = [row["commits"] for row in theirs if "commits" in row]
        assert [c["subject"] for c in made] == ["B1: the page", "by hand"]
        assert made[-1]["sha"] == sha
        assert ["an experiment" in Path(row["patch"]).read_text()
                for row in theirs if "patch" in row] == [True]
        assert {row["repo"] for row in rows if row.get("cut")} == {str(sib)}

    # none of its session's on the branch: the base takes the commit
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            sib, "values.yaml", "by hand\n", "by hand"), step="wrap-up",
            wrap_ups=[wraps_up(repo, sib)])
        assert real_log(sib) == ["B1: the chart", "by hand", "P2: the chart",
                                 "init"]
        assert put_asides(slice_dir) == ([], [])


def test_a_commit_the_wrap_up_is_taken_off_a_base_with_is_kept():
    """Its session, or somebody beside it, commits on the base itself: the
    base goes back and the wrap-up is left out, but the commit has a branch."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def on_the_base(loop):
            sh(sib, "checkout", "-q", "main")
            commit_file(sib, "values.yaml", "by hand\n", "by hand")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib, on_the_base)])
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(sib) == ["P2: the chart", "init"]
        assert real_log(sib, "aside/074-wrap-up") == ["by hand",
                                                      "P2: the chart", "init"]
        [event] = left_out_event(slice_dir)
        assert "kept on `aside/074-wrap-up`" in event["headline"]


def test_an_edit_by_hand_is_not_put_to_a_doc_writer_that_is_taken_up_again():
    """The stop found the sibling clean, so what is there at the resume is not
    its session's: nobody nudges it to commit that. What the session left
    uncommitted itself, it finds as it was."""
    for left in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            stopped_in_the_docs(
                slice_dir, repo, sib, "sess-crashed",
                *([lambda loop, sib=sib: half_a_page(sib)] if left else []))
            if not left:
                (sib / "chart.yaml").write_text("chart: 2 # by hand\n")

            def finishes(loop, sib=sib, left=left):
                assert bool(sh(sib, "status", "--porcelain")) is left
                if left:
                    sh(sib, "commit", "-qam", "docs: the chart")

            r = RealGitLoop(slice_dir, [
                (*V["doc_done"], finishes),
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo)
            r._nudge = None
            assert run_to_exit(r) == 0 and not r.script
            assert real_log(sib)[0] == ("docs: the chart" if left
                                        else "P2: the chart")
            assert len(put_asides(slice_dir)[0]) == (0 if left else 1)


def test_a_test_fixers_round_takes_nobody_elses_commit_back():
    """An `issues` leaves no commit of its own on the base, which are those
    its verdict reports. One made beside them has a branch before the base goes
    back, and so has everything where the verdict reports none."""
    for lists in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, _, sib, _ = tail_world(tmp)

            def works(loop, sib=sib, lists=lists):
                mine = commit_file(sib, "test.yaml", "a try\n", "a try")
                commit_file(sib, "values.yaml", "by hand\n", "by hand")
                return [mine] if lists else []

            rec = fixer_in(sib, slice_dir, works)
            assert (rec["as"], rec["taken_back"]) == ("issues", 2)
            assert real_log(sib) == ["init"]
            [row], [event] = put_asides(slice_dir)
            assert [c["subject"] for c in row["commits"]] == [
                *([] if lists else ["a try"]), "by hand"]
            assert real_log(sib, "aside/074-test-fixer")[0] == "by hand"
            # for whatever reports the round to say
            assert event is None and "`aside/074-test-fixer`" in rec["summary"]


def test_a_test_fixers_round_starts_from_what_was_done_by_hand_over_a_stop():
    """The stop came before it had a session. A commit made on the base since
    then stays on it when the round's own work is taken back, and an edit is
    set aside, not put to the fixer as its own."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, _, sib, _ = tail_world(tmp)
        rec = {"role": "test-fixer", "round": 1, "sweep": 1, "repo": str(sib),
               "component": "chart", "tests": None,
               "head_before": sh(sib, "rev-parse", "HEAD")}
        by_hand = commit_file(sib, "values.yaml", "by hand\n", "by hand")
        (sib / "chart.yaml").write_text("chart: 1  # an experiment\n")
        found = []

        def works(loop):
            found.append(sh(sib, "status", "--porcelain"))
            return [commit_file(sib, "test.yaml", "a try\n", "a try")]

        rec = fixer_in(sib, slice_dir, works, rec)
        assert found == [""]
        assert (rec["head_before"], rec["taken_back"]) == (by_hand, 1)
        assert real_log(sib) == ["by hand", "init"]
        [row], _ = put_asides(slice_dir)
        assert "an experiment" in Path(row["patch"]).read_text()


def test_a_kill_between_two_repos_merges_lands_the_rest_on_resume():
    """Its gates were green, so the wrap-up's work is done: no session, no
    gate and nothing taken back, and its commits on record once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        wu = load_state(slice_dir)["wrap_up"]
        assert wu["green"] is True and wu["outcome"] is None
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "P2: the chart"

        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert not r2.wrap_up_sessions
        assert r2.wrap_gate_calls == [] == r2.doc_gate_calls
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "B1: the chart"
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [rec] = [rec for rec in state["base_dispatches"]
                 if rec["role"] == "wrap-up"]
        assert [c["sha"] for c in rec["commits"]] == [
            sh(root, "log", "--format=%H", "--grep=^B1:")
            for root in (repo, sib)]
        assert "~~B1" in load_report(slice_dir)
        assert criterion(slice_dir) == "The page says 6."


def test_a_commit_made_by_hand_over_a_stop_is_never_undone_with_the_wrap_up():
    """The operator's, on the sibling's base while the run stood between the
    two merges: the wrap-up's branch no longer fast-forwards there, so all of
    it is left out, its merge in the other repo undone, and that commit
    stays. What lay uncommitted beside it is put aside."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        assert real_log(repo)[0] == "B1: the page"
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        (sib / "notes.txt").write_text("the operator's, uncommitted\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(sib) == ["the operator's", "P2: the chart", "init"]
        # what lay uncommitted beside it is no session's to commit
        assert not sh(sib, "status", "--porcelain")
        [row], [_] = put_asides(slice_dir)
        assert (Path(row["untracked"]) / "notes.txt").read_text() == \
            "the operator's, uncommitted\n"
        assert left_out_event(slice_dir)


def test_a_stop_inside_the_leave_out_of_a_green_wrap_up_starts_it_over():
    """Its branches did not land and were being undone: the resume does not
    try them again."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        r2 = RealGitLoop(slice_dir, [], resume=True, repo_root=repo)

        def stops(*args, **kw):
            raise KeyboardInterrupt

        r2._wrap_up_restore_store = stops
        assert run_to_exit(r2) == 130
        assert load_state(slice_dir)["wrap_up"]["outcome"] is None

        r3 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r3) == 0 and not r3.script
        assert len(r3.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "the operator's",
                                 "P2: the chart", "init"]


def test_a_stopped_wrap_up_is_undone_before_a_phase_the_stop_added_runs():
    """The store and the criteria go back first, so what that phase's agents
    enter stays; the stage starts over on it when the run gets there."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (repo / "app.py").write_text("half done\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        assert criterion(slice_dir) == "The page says 6."
        append_phase("3", "Added over the stop")(r)

        def enters(loop):
            assert criterion(slice_dir) == "The page says 5."
            assert (repo / "app.py").read_text() == "app = 2\n"
            close_out_store.append_entry(slice_dir, "Bugs", "P3's own", "body",
                                         consequence="c", provenance="read P3")

        seen = []
        r2 = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap", enters)),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, lambda loop: seen.append(
                close_out_store.live_ids(slice_dir)))])
        assert run_to_exit(r2) == 0 and not r2.script
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B2 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B1" not in seen[0] and "B2" in seen[0]
        assert real_log(repo) == ["B1: the page", "P3: the gap",
                                  "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert "P3's own" in load_report(slice_dir)
        assert load_state(slice_dir)["doc_phase"]["phases"] == ["1", "2", "3"]


def wording(slice_dir):
    return {item["id"]: item["description"] for item in json.loads(
        (slice_dir / "verification.json").read_text())["items"]}


def words(slice_dir, vid, text):
    """A criterion worded by hand, or a new one entered."""
    path = slice_dir / "verification.json"
    data = json.loads(path.read_text())
    item = next((i for i in data["items"] if i["id"] == vid), None)
    if item is None:
        item = {**data["items"][0], "id": vid}
        data["items"].append(item)
    item["description"] = text
    path.write_text(json.dumps(data))


def test_what_was_written_over_a_wrap_ups_stop_stays_when_it_starts_over():
    """The operator adds a phase with its criterion, enters an entry, strikes
    one and notes on another while the run stands stopped in the wrap-up, by a
    limit or an interrupt. The resume takes back what the wrap-up wrote, its
    rewording and its strike, and nothing of theirs: the phase is ruled on its
    criterion. A criterion they reworded after the session is as they left it,
    and the log names the commit that holds what the other replaced."""
    for ends in ("limit", "interrupt"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            for headline in ("struck by hand", "noted by hand"):
                close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                             consequence="c", provenance="read P1")
            sh(specs, "add", "-A")
            sh(specs, "commit", "-qm", "the criteria")

            def wrote(loop, slice_dir=slice_dir, ends=ends):
                words(slice_dir, "V02", "The chart is 2.")
                close_out_wrap_up.leave_entry(slice_dir, "B3", "wrap-up", "looked at it")
                close_out_store.append_entry(slice_dir, "Bugs", "the wrap-up's own",
                                             "b", consequence="c", by="wrap-up")
                if ends == "interrupt":
                    raise KeyboardInterrupt

            _, session = wraps_up(repo, sib, wrote)
            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[(WEEKLY_LIMIT_TEXT if ends == "limit"
                                       else WRAP_DONE, session)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (7 if ends == "limit" else 130)
            assert load_state(slice_dir)["run_phase"] == "wrap-up"
            assert list(load_state(slice_dir)["wrap_up"]["reworded"]) == [
                "V01", "V02"]
            assert wording(slice_dir)["V01"] == "The page says 6."

            append_phase("3", "Added over the stop")(r)
            words(slice_dir, "V04", "The gap is closed.")
            words(slice_dir, "V02", "The chart is 7.")
            words(slice_dir, "V03", "The door is open.")
            sh(specs, "commit", "-qam", "plan: P3 and V04")
            close_out_edits.strike_entry(slice_dir, "B2", "not worth it")
            close_out_edits.add_note(slice_dir, "B3", "the operator", "seen on dev")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c", provenance="witnessed")
            theirs = {"V01": "The page says 5.", "V02": "The chart is 7.",
                      "V03": "The door is open.", "V04": "The gap is closed."}

            def finds(loop, slice_dir=slice_dir, theirs=theirs):
                assert wording(slice_dir) == theirs
                assert close_out_store.live_ids(slice_dir) == {"B1", "B3", "B5", "E1"}
                assert "had left in repo and Sibling as it was cut short" in \
                    entry_of_store(slice_dir, "E1")["headline"]
                assert entry_of_store(slice_dir, "B2")["strike"]["reason"] \
                    == "not worth it"
                b3 = entry_of_store(slice_dir, "B3")
                assert not b3["wrap_up"]
                assert [n["text"] for n in b3["notes"]] == [["seen on dev"]]
                assert entry_of_store(slice_dir, "B5")["headline"] \
                    == "entered by hand"

            r2 = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap", finds)),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo,
                wrap_ups=[wraps_up(repo, sib)])
            assert run_to_exit(r2) == 0 and not r2.script
            ruled_on = json.loads((slice_dir / "verification.json").read_text())
            assert {i["id"]: i["verdict"] for i in ruled_on["items"]} \
                == dict.fromkeys(theirs, "pass")
            [line] = [line for line in (slice_dir / "log.txt").read_text()
                      .splitlines() if "is worded as it was before" in line]
            assert "criterion V01 " in line
            held = sh(specs, "show", f"{line.split()[-1]}:./"
                      + str((slice_dir / 'verification.json').relative_to(specs)))
            assert "The page says 6." in held and "The gap is closed." in held


def left_nothing_on_record(slice_dir):
    """The state as a driver killed with the wrap-up's session leaves it."""
    state = load_state(slice_dir)
    for key in ("reworded", "added", "removed"):
        del state["wrap_up"][key]
    (slice_dir / "state.json").write_text(json.dumps(state))


def criteria_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())[
        "entries"] if e["headline"].startswith("Acceptance criteria went back")]


def test_a_criterion_changed_over_a_drivers_death_goes_back_with_its_commit():
    """The driver died with the wrap-up's session, so nothing on record says
    what the session left: each criterion worded otherwise goes back, the log
    names it, and the commit it names holds the words."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        words(slice_dir, "V01", "The page says 7.")
        seen = []
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: (
                seen.append(criterion(slice_dir))))])
        assert run_to_exit(r2) == 0
        assert seen == ["The page says 5."]
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 7." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_what_went_back_over_a_drivers_death_is_an_event_with_both_wordings():
    """The slice is ruled on words the operator had replaced, and only the log
    said so (review of W3's fixes, advisory 15). One they took out comes back
    too, and one that came stays, since nothing says whose it is. A stop with
    the session's end on record enters nothing: it tells theirs apart."""
    for killed in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            sh(specs, "commit", "-qam", "the criteria")

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            if killed:
                left_nothing_on_record(slice_dir)
            words(slice_dir, "V02", "The chart is 7.\nFor good.")
            words(slice_dir, "V04", "The gap is closed.")
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [i for i in data["items"] if i["id"] != "V03"]
            path.write_text(json.dumps(data))
            seen = []
            r2 = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(
                    WRAP_DONE, lambda loop, seen=seen, slice_dir=slice_dir:
                    seen.append(wording(slice_dir)))])
            assert run_to_exit(r2) == 0
            if not killed:
                assert seen == [{"V01": "The page says 5.",
                                 "V02": "The chart is 7.\nFor good.",
                                 "V04": "The gap is closed."}]
                assert criteria_event(slice_dir) == []
                continue
            assert seen == [{
                "V01": "The page says 5.", "V02": "The chart is 1.",
                "V03": "The door is shut.", "V04": "The gap is closed."}]
            [event] = criteria_event(slice_dir)
            assert event["headline"].endswith(": V01, V02 and V03")
            body = "\n".join(event["body"])
            assert ("**V02** read:\n\n> The chart is 7.\n> For good.\n\nand "
                    "reads again:\n\n> The chart is 1.") in body
            assert ("**V03** was gone, and reads again:\n\n> The door is "
                    "shut.") in body
            sha = re.search(r"spec repo's `([0-9a-f]{12})`", body).group(1)
            assert "The chart is 7." in sh(
                specs, "show", f"{sha}:./{path.relative_to(specs)}")
            log = (slice_dir / "log.txt").read_text()
            assert ("criterion V04 came since the wrap-up began, and nothing "
                    "says who added it: it stays") in log
            assert "criterion V03 is there again as it was before" in log


def test_a_kill_between_that_event_and_the_criteria_leaves_one_event():
    """It is entered first, so that no change goes unsaid, and once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        with patched(run_loop.take_back, take_criteria=lambda *a: killed(r)):
            assert run_to_exit(RealGitLoop(slice_dir, [], resume=True,
                                           repo_root=repo)) == 130
        assert criterion(slice_dir) == "The page says 6."
        assert len(criteria_event(slice_dir)) == 1
        assert run_to_exit(RealGitLoop(
            slice_dir, [V["doc_done"],
                        (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])) == 0
        assert criterion(slice_dir) == "The page says 5."
        assert len(criteria_event(slice_dir)) == 1


def test_a_file_a_hand_edit_broke_over_a_wrap_ups_stop_stops_the_resume():
    """One comma too many, and what was written there over the stop was put
    away under the file as it stood before (review of W3's fixes, advisory
    16). Put right, the resume takes back the wrap-up's and nothing else. One
    that ran to its end and left a file broken is taken back as ever."""
    for name in ("close-out.json", "verification.json"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            words(slice_dir, "V02", "The gap is closed.")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c")
            path = slice_dir / name
            good = path.read_text()
            broken = good[:good.rindex("]")] + "," + good[good.rindex("]"):]
            path.write_text(broken)
            sh(specs, "commit", "-qam", "by hand")
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(RealGitLoop(
                    slice_dir, [], resume=True, repo_root=repo)) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert bail["details"].startswith(
                f"{path} is not valid JSON: "), bail["details"]
            assert path.read_text() == broken
            path.write_text(good)
            r = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])
            assert run_to_exit(r) == 0
            assert wording(slice_dir) == {"V01": "The page says 5.",
                                          "V02": "The gap is closed."}
            assert entry_of_store(slice_dir, "B2")["headline"] \
                == "entered by hand"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            slice_dir / "verification.json").write_text("{"))
        assert given == {"V01": "The page says 5."}


def test_a_criterion_a_left_out_wrap_up_added_goes_and_one_it_took_out_is_back():
    """Neither did, and no line said so."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def splits(loop):
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [{**data["items"][0], "id": vid}
                             for vid in ("V02", "V03")]
            path.write_text(json.dumps(data))

        _, given = left_out_for_a_red(slice_dir, repo, sib, splits)
        assert given == {"V01": "The page says 5."}
        log = (slice_dir / "log.txt").read_text()
        assert ("criterion V01 is there again as it was before the wrap-up; "
                "the file without it is in ") in log
        for vid in ("V02", "V03"):
            assert (f"criterion {vid}, which the wrap-up added, is taken out; "
                    "it is in ") in log


def left_out_for_a_red(slice_dir, repo, sib, *also, before=None):
    """The world's run to its end with the wrap-up left out for a red of its
    own, `before` a step's effect ahead of it and `also` the rest of its
    session; the loop, and the criteria as the hold found them."""
    given = []
    script = coded(repo, sib)
    if before:
        script[2] = (*V["review_signoff"], before)
    r = RealGitLoop(slice_dir, [
        *script, V["doc_done"],
        (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
        wrap_ups=[wraps_up(repo, sib, *also)], doc_gates=[False, False])
    r._owed_hold = lambda: given.append(wording(slice_dir))
    assert run_to_exit(r) == 0
    assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
    return r, given[0]


def test_a_criterion_not_committed_before_the_wrap_up_goes_back_to_its_words():
    """They are committed with the store before the dispatch, so that what a
    left-out wrap-up reworded goes back to them and not to the last commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(
            slice_dir, repo, sib, lambda loop: words(slice_dir, "V01", "Else."),
            before=lambda loop: words(slice_dir, "V01", "The page says 4."))
        assert given == {"V01": "The page says 4."}


def test_what_a_left_out_wrap_up_reworded_is_in_the_history():
    """Also where its session never committed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib)
        assert given == {"V01": "The page says 5."}
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 6." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_a_wrap_up_is_taken_back_where_there_were_no_criteria():
    """The store goes back, and no verification.json is made of nothing."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        path = slice_dir / "verification.json"

        def gone(loop):
            path.unlink()
            sh(specs, "commit", "-qam", "no criteria")

        there = []
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2], (*V["review_signoff"], gone), V["doc_done"],
            (*V["test_clean"], lambda loop: (
                write_criteria(slice_dir, {}),
                pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, doc_gates=[False, False], wrap_ups=[(
                WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page",
                    lambda loop: close_out_edits.strike_entry(
                        slice_dir, "B1", "fixed", by="wrap-up")))])
        r._owed_hold = lambda: there.append(
            (path.exists(), close_out_store.live_ids(slice_dir)))
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        [(exists, live)] = there
        assert not exists and "B1" in live
        [event] = left_out_event(slice_dir)
        assert event["left_out"], "nothing failed on the way"


def test_a_left_out_wrap_up_gives_back_the_criteria_and_what_it_reconciled():
    """The criterion it reworded stands as it was worded, in the spec repo's
    commit too, and an entry it struck without being given it is live again,
    with a note of what it did."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        close_out_store.append_entry(slice_dir, "Notable events", "a stop", "body",
                                     consequence="none", provenance="witnessed")

        def reconciles(loop):
            close_out_edits.strike_entry(slice_dir, "E1", "resolved", by="wrap-up")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, reconciles)],
            doc_gates=[False, False])
        given = []
        r._owed_hold = lambda: given.append(
            (criterion(slice_dir), sh(specs, "status", "--porcelain", "--",
                                      str(slice_dir / "verification.json"))))
        assert run_to_exit(r) == 0
        wu = load_state(slice_dir)["wrap_up"]
        assert (wu["outcome"], wu["entries"]) == ("left_out", ["B1"])
        assert given == [("The page says 5.", "")]
        assert {"B1", "E1"} <= close_out_store.live_ids(slice_dir)
        event = next(e for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
            if e["id"] == "E1")
        [note] = [n for n in event["notes"]
                  if n.get("history") == close_out_entry.DROPPED]
        assert "left out of the landing" in note["text"][0]
        assert real_log(repo) == ["P1: the app", "init"]


def test_an_entry_entered_while_a_left_out_wrap_up_worked_stays_once():
    """Another session's, in the store the leave-out takes back: it is there
    after it, and the landing the operator then asks for finds it on both
    sides, so it brings back no second one."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            close_out_store.append_entry(slice_dir, "Bugs", "another session's", "b",
                                         consequence="c", by="the operator"),
            close_out_edits.add_note(slice_dir, "B1", "the operator", "seen on dev")))
        [event] = left_out_event(slice_dir)
        rec = event["left_out"]
        before, left = (json.loads(sh(specs, "show", f"{rec[key]}:{rec['path']}"))
                        for key in ("before", "store"))
        assert entry_of_store(slice_dir, "B2")["headline"] == "another session's"
        assert close_out_wrap_up.restore_wrap_up_writes(
            slice_dir, before, left, {}, "it landed") == ["B1"]
        b1 = entry_of_store(slice_dir, "B1")
        assert b1["strike"]["reason"] == "fixed"
        assert [n["text"] for n in b1["notes"] if not n.get("history")] == [
            ["seen on dev"]]
        assert [e["headline"] for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]].count(
            "another session's") == 1


def test_a_left_out_wrap_ups_event_names_what_the_run_stops_on():
    """An entry owed before the push, or before Acceptance, that the
    wrap-up was to settle: the run stops on it, so the event does not say that
    nothing comes of the leave-out in this run. It is the record's all the
    same."""
    for due, ids in ((None, None), ("push", "B2"), ("test", "B2")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            close_out_store.append_entry(slice_dir, "Bugs", "an address goes out", "b",
                                         consequence="it is public", due=due)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo,
                             wrap_ups=[({"outcome": "blocked",
                                         "summary": "no gate"},
                                        lambda loop: None)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (4 if due else 0)
            [event] = left_out_event(slice_dir)
            assert event["consequence"] == (
                f"the run stops on {ids} before anything goes out, owed before "
                "that and unsettled without the wrap-up; what the table gave "
                "the wrap-up comes to the operator in the close-out, said as "
                "not reached" if ids else run_loop.WRAP_UP_LEFT_OUT_CONSEQUENCE)
            assert close_out_routes.route(event)[0] == "record"
            if due:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "owed_hold" and ids in bail["details"]


def test_the_wrap_up_is_a_required_agent_refused_when_missing():
    assert "wrap-up" in driver_config.REQUIRED_AGENTS
    assert driver_config.MODELS["wrap-up"] == ("opus", "xhigh")
    assert driver_config.TIMEOUTS["wrap-up"] == 7200
    assert role_verdicts.VERDICTS["wrap-up"] == {"done", "blocked"}
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir()
        for role in driver_config.REQUIRED_AGENTS:
            if role != "wrap-up":
                (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        err = io.StringIO()
        with patched(kc_session, AGENTS_DIR=agents), \
                contextlib.redirect_stderr(err):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a missing wrap-up.md must exit 2")
        assert "agent definition(s) not found: wrap-up" in err.getvalue()


# -- optional phases (.aiworkflowrc) -----------------------------------------

def test_a_project_that_runs_no_test_phase_is_pushed_and_its_criteria_ruled():
    """The driver owes the push, since no procedure doc makes it. Then nothing
    but a session rules the criteria, and it is told of no push, no rebase, no
    lease and no stage: it goes by the code and the suites."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, devlock=True))
        (slice_dir.parent.parent / "scripts").mkdir()
        ruled_plan(slice_dir, "prd app — roll prd once dev verifies")
        out = []
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            (*V["test_clean"], lambda loop: out.extend(pushes(loop)))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert out == [(str(repo), "main")], "delivered before it is ruled on"
        prompt = flat(agent_prompt(r))
        assert ("This project runs no test phase and has no procedure doc for "
                "one, so rule the slice's acceptance criteria from the code "
                "and the suites.") in prompt
        assert ("push, deploy and promote nothing. Deterministic facts from "
                "the driver: - The slice folder is ") in prompt
        assert "- The driver delivers this slice: - " in prompt
        assert "nobody knows how its build ended, if it has one" in prompt
        assert "loop-tail gate sweep" in prompt
        for word in ("devlock", "rebase", "pre-authorized", "test-plan.md",
                     "procedure doc orders", "promotion pipeline",
                     "is nudged back"):
            assert word not in prompt, word
        assert "prd authorized" not in load_report(slice_dir), "not applied"
        state = load_state(slice_dir)
        assert (state["run_phase"], state["test_rounds"]) == ("done", 1)
        assert [(s["code"], s["state"]) for s in state["progress"]][-1] == (
            "acceptance", "done")


def test_with_no_test_phase_a_criterion_holds_the_run_as_in_any_project():
    """One nobody ruled on stops it after a nudge, and one the slice falls
    short of is a phase, which is delivered and ruled on in its turn."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        write_criteria(slice_dir, PASSED, {})
        coded = [V["exec_done"], V["review_signoff"]]
        r = ScriptedLoop(slice_dir, [*coded, V["test_clean"]], repo_root=repo)
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3 and len(nudges) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "unverified"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        def finds(loop):
            append_phase("2", "Meet V02")(loop)
            write_criteria(slice_dir, PASSED, {
                "verdict": "fail", "rationale": "It does not.",
                "evidence": ["src/app.py: `ok = False`"]})
        r = ScriptedLoop(slice_dir, [
            ("test-agent", {"outcome": "findings", "summary": "V02"}, finds),
            *coded, (*V["test_clean"], records_verdicts)],
            resume=True, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert (state["generation"], state["test_rounds"]) == (1, 3)
        assert [role for role, *_ in r.spawned] == [
            "test-agent", "code-writer", "code-reviewer", "test-agent"]


def test_a_project_with_no_doc_phase_ends_when_the_test_phase_is_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(doc=False))
        script = [V["exec_done"], V["review_signoff"],
                  V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not [role for role, *_ in r.spawned if role == "doc-writer"]
        assert load_state(slice_dir)["run_phase"] == "done"


def test_a_project_that_runs_neither_phase_still_pushes_what_it_committed():
    """The Ansible shape: phases merge, the driver pushes, and the criteria
    are ruled."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "test-agent"]
        assert (str(repo), "main") in pushes(r)


def test_the_drivers_own_push_honours_a_plan_hold():
    """With `test_phase` off the driver is the pusher, so the plan's holds bind
    it exactly as they bind the test agent — reported, never pushed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        (slice_dir / "plan.md").write_text(
            f"# plan\n\n## Push holds\n\n- {PROJECT} — prd rolls on this "
            "push\n\n" + phase_section("1", "First phase"))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []
        assert "Push repo by hand when its hold lifts" in load_report(slice_dir)


def test_a_project_that_never_pushes_reports_no_outstanding_keystroke():
    """A standing mode is not an outstanding action: `push.enabled = false`
    says every run stays local, so there is nothing for the operator to do
    later — unlike a plan hold, which is one slice's exception."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert "hold lifts" not in load_report(slice_dir)


def test_the_test_dispatch_names_the_push_check_only_where_one_runs():
    """The push check and its nudges bind the test agent only where the
    project pushes; a project that never pushes runs no check, so its
    dispatch says nothing of one."""
    said = "the driver checks that every repo this slice committed to"
    for push in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(push=push))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], repo_root=repo)
            assert run_to_exit(r) == 0
            test_prompt = flat(next(p for role, p in r.prompts
                                    if role == "test-agent"))
            assert (said in test_prompt) is push, push


def test_push_disabled_leaves_every_commit_local():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []


def test_with_no_test_phase_the_drivers_push_takes_the_devlock():
    """The stage is the project's, whoever pushes to it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert at_push == [True]
        assert not (scripts_dir / "dev-holder").exists(), "let go at the end"


def test_with_no_test_phase_and_no_push_the_session_takes_no_lease():
    """It checks no stage, and nothing of the slice's reaches one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False, devlock=True))
        (slice_dir.parent.parent / "scripts").mkdir()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     V["test_clean"]], repo_root=repo)
        seeded = []
        r.on_start = lambda: seeded.extend(load_state(slice_dir)["progress"])
        assert run_to_exit(r) == 0 and not r.script
        assert seeded[-1]["code"] == "acceptance", \
            "its step is known from the start"
        assert "devlock ACQUIRED" not in (slice_dir / "log.txt").read_text()
        prompt = agent_prompt(r)
        assert "Pushing is this phase's" not in prompt
        assert run_loop.GENERATION_RIDER_DELIVERED in prompt


def test_a_repo_with_no_aiworkflowrc_cannot_be_driven():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".aiworkflowrc").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


# A phase that switches `[push] enabled = true` on — every project's first
# deploy slice does — got no push check: `cfg` is read once, at the run's start
# (AIWF-80). The driver reads `push.enabled` again at each push point — the
# push check, and its own push with `test_phase` off — and nothing else in the
# config.

def rewrites_rc(config):
    """A script step's effect: the session rewrote the repo's
    `.aiworkflowrc`."""
    def effect(loop):
        (loop.repo_root / ".aiworkflowrc").write_text(config)
    return effect


def test_a_phase_that_switches_push_on_gets_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        script = [(*V["exec_done"], rewrites_rc(rc())), V["review_signoff"],
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "3"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1 and "3 commit(s)" in nudges[0]
        assert pushes(r) == []


def test_a_phase_that_switches_push_on_without_a_test_phase_gets_the_drivers_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [(*V["exec_done"], rewrites_rc(rc(test=False, doc=False))),
                  V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == [(str(repo), "main")]
        assert r.cfg.takes_origin is False and r._takes_origin() is True


def test_a_phase_that_switches_push_off_gets_no_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(push=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        # pushing, this would be nudged
        r.fake_git.unpushed[str(repo)] = "3"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("a project that stopped pushing is not nudged"))
        assert run_to_exit(r) == 0
        assert pushes(r) == []


def test_a_config_broken_mid_run_bails_at_the_push_check_and_resumes():
    """Not the exit 2 a config broken before the run gives: the run's own
    work broke it, so fixing the file and resuming is the way out. Broken by
    the review, after Refactoring read it, Delivery is the next to read it;
    broken by the test agent, the push check behind that session."""
    broken = rewrites_rc(rc() + "[push]\nenable = false\n")
    for script, stage in (
            ([(*V["review_signoff"], broken), *TAIL], "delivery"),
            ([V["review_signoff"], V["doc_done"], (*V["test_clean"], broken)],
             "acceptance")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], *script],
                             repo_root=repo)
            assert run_to_exit(r) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert "unknown key(s): `enable`" in bail["details"]
            assert "`push.enabled`" in bail["details"]
            assert "fix it, then resume" in bail["details"]
            assert load_state(slice_dir)["run_phase"] == stage
            assert pushes(r) == []

            (repo / ".aiworkflowrc").write_text(rc())
            r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                              repo_root=repo)
            assert run_to_exit(r2) == 0
            assert load_state(slice_dir)["run_phase"] == "done"


def test_a_phase_that_switches_the_doc_phase_off_still_gets_it():
    """Only `push.enabled` is read again: the rest of the config is the one
    the run started with."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(doc=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]


# -- the devlock --------------------------------------------------------------

def watch_push_holder(loop, holder):
    """Wrap the loop's git so every `git push` records whether the devlock's
    holder note was in place at the moment of the push."""
    inner = loop.git
    seen = []

    def watching(*args, **kwargs):
        if args and args[0] == "push":
            seen.append(holder.exists())
        return inner(*args, **kwargs)

    loop.git = watching
    return seen


def test_devlock_held_for_the_test_phase_only():
    """What is written before the push, the wrap-up's fixes and the docs, is
    written with the lease free, and nothing of the driver's goes out before
    Acceptance or after it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        plant_waiting(slice_dir)
        events = []

        def wraps(loop):
            events.append(("wrap-up", (scripts_dir / "dev-holder").exists()))

        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "done", "summary": "ok"},
             lambda loop: events.append(
                 ("doc", (scripts_dir / "dev-holder").exists()))),
            ("test-agent", {"outcome": "clean", "summary": "ok"},
             lambda loop: events.append(
                 ("test", (scripts_dir / "dev-holder").exists()))),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wraps)])
        at_push = watch_push_holder(r, scripts_dir / "dev-holder")
        assert run_to_exit(r) == 0
        assert events == [("wrap-up", False), ("doc", False), ("test", True)]
        assert at_push == []
        assert not (scripts_dir / "dev-holder").exists(), "released at end"
        log = (slice_dir / "log.txt").read_text()
        assert [line.split("devlock ACQUIRED ")[1]
                for line in log.splitlines()
                if "devlock ACQUIRED" in line] == ["(slice 074 acceptance)"]
        assert log.count("devlock released") == 1


def test_the_devlock_is_free_while_what_a_test_round_found_is_written():
    """The phase, its review and the docs can take an hour and more, on a
    stage that carries the slice's push already (C4 of the tail's redesign).
    A phase the plan gained beside a clean round is the same."""
    for outcome in ("findings", "clean"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
            holder = slice_dir.parent.parent / "scripts" / "dev-holder"
            holder.parent.mkdir()
            held = []

            def notes(name, *also, held=held, holder=holder):
                def effect(loop):
                    held.append((name, holder.exists()))
                    for step in also:
                        step(loop)
                return effect

            script = [
                V["exec_done"], V["review_signoff"], V["doc_done"],
                ("test-agent", {"outcome": outcome, "summary": "a gap"},
                 notes("test", append_phase("2", "The gap"))),
                (*V["exec_done"], notes("code")),
                (*V["review_signoff"], notes("review")),
                (*V["doc_done"], notes("docs")),
                (*V["test_clean"], notes("test"))]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert held == [("test", True), ("code", False),
                            ("review", False), ("docs", False),
                            ("test", True)], outcome
            assert not holder.exists()


def test_devlock_released_on_bail():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(devlock=True))
        scripts_dir = slice_dir.parent.parent / "scripts"
        scripts_dir.mkdir()
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        assert not (scripts_dir / "dev-holder").exists()


def test_devlock_unconfigured_is_a_noop():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)   # the default rc names no lease
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.devlock.configured


def test_a_stop_in_the_waits_work_leaves_the_lease_to_its_holder():
    """Whatever ends the wait, this lock is not held after it, so the run's
    release does not take the other holder's note away."""
    for stop in (Bailout("timeout"), KeyboardInterrupt()):
        with tempfile.TemporaryDirectory() as tmp:
            lease, holder = Path(tmp) / "devlock.lease", Path(tmp) / "dev-holder"
            holder.write_text("session: someone else\n")
            fd = os.open(lease, os.O_RDWR | os.O_CREAT, 0o644)
            fcntl.flock(fd, fcntl.LOCK_EX)

            def work(stop=stop):
                raise stop

            try:
                lock = loop_locks.DevLock(lease)
                try:
                    lock.acquire("test phase", lambda m: None,
                                 lambda s: None, work=work)
                except (Bailout, KeyboardInterrupt) as e:
                    assert e is stop
                else:
                    raise AssertionError("the wait went on")
                assert not lock.held
                lock.release(lambda m: None)
                assert holder.read_text() == "session: someone else\n"
            finally:
                os.close(fd)


# -- resume / reattach --------------------------------------------------------

def test_a_question_the_driver_died_with_is_put_by_the_resume():
    """Its record was on disk and its exit was not, so nobody was asked: the
    resume exits 4 with it, and does not take the plan as it stands for the
    answer. The resume after that does."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        asked = json.loads((slice_dir / "bailout.json").read_text())
        state = load_state(slice_dir)
        del state["exit"]           # as a kill before the exit leaves it
        (slice_dir / "state.json").write_text(json.dumps(state))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text()) == asked
        assert len(load_state(slice_dir)["bailouts"]) == 1

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script

    # an earlier driver's question was asked, and the one that died after it
    # had its answer
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_issues"],
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        assert run_to_exit(r) == 4

        def dies(loop):
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], dies)], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script


def test_no_kill_behind_a_review_loses_what_it_found():
    """Nor one behind the operator's answer: the phases it read are read once
    its fix phases, or its question, are on record with them, and the question
    is there until its phase is."""
    def killed_at(k, loop, armed):
        """The review's record, `loop` dead at the `k`th save once `armed`."""
        real, saves = loop._save_state, []

        def save():
            real()
            if armed(loop):
                saves.append(1)
                if len(saves) == k:
                    raise KeyboardInterrupt
        loop._save_state = save
        with contextlib.suppress(AssertionError, KeyboardInterrupt,
                                 SystemExit):
            loop.run()
        assert len(saves) >= k
        return load_state(loop.slice_dir)["review"]

    for k in range(1, 9):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], reviewed(BLOCKER)],
                             repo_root=repo)
            rv = killed_at(k, r, lambda loop: not loop.script)
            assert not rv["reviewed"] or rv["fix_phases"], k

    for k in range(1, 9):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_issues"], V["exec_done"],
                V["review_issues"]], repo_root=repo)
            assert run_to_exit(r) == 4
            r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
            rv = killed_at(k, r, lambda loop: True)
            assert rv["question"] or "3" in rv["fix_phases"], k


def test_a_review_whose_question_is_not_on_record_yet_is_made_again():
    """What the review came to and the question it asks go to the disk with
    the stop's own record. A driver killed before that leaves the phases
    unread, never read with their findings nobody's or a question answered
    that nobody was asked."""
    def dies():
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], reviewed(BLOCKER),
                                     V["exec_done"], V["review_issues"]],
                         repo_root=repo)
        r._restore_bases = dies
        with contextlib.suppress(KeyboardInterrupt):
            run_to_exit(r)
        assert not r.script and not (slice_dir / "bailout.json").exists()
        review = load_state(slice_dir)["review"]
        assert (review["runs"], review["question"]) == (1, None)
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script


def test_a_resume_past_the_review_skips_the_full_run_and_the_review():
    """At each step after it: the run on record stands, and the run goes on
    at the step it stopped in."""
    assert driver_config.PAST_REVIEW == ("wrap-up", "docs", "delivery",
                                         "acceptance")
    for run_phase, roles in (
            ("wrap-up", ["doc-writer", "test-agent"]),
            ("docs", ["doc-writer", "test-agent"]),
            ("delivery", ["test-agent"]), ("acceptance", ["test-agent"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True)])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, TAIL[-len(roles):], resume=True,
                             repo_root=repo)
            assert run_to_exit(r) == 0
            assert [role for role, *_ in r.spawned] == roles, run_phase
            assert r.sweep_calls == []


def test_a_phase_a_stop_added_runs_before_the_step_the_run_stopped_in():
    """The plan is the queue at each step after the review: the phase runs, a
    review reads it, and the docs follow it, again where they were written
    already."""
    for run_phase, docs_before in (("wrap-up", 0), ("docs", 0),
                                   ("delivery", 1), ("acceptance", 1)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True), ("2", "Added")])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert [(role, n) for role, _, n, *_ in r.spawned] == [
                ("code-writer", 1), ("code-reviewer", 1),
                ("doc-writer", docs_before + 1), ("test-agent", 1)]
            assert r.sweep_calls == [], "the green run on record stands"
            ds = load_state(slice_dir)["doc_phase"]
            assert ds["phases"] == (["2"] if docs_before else ["1", "2"])


def test_a_bail_leaves_run_phase_at_its_stage_and_resume_reenters_it():
    """Slice 209's second waste: the doc phase bailed, and the resume replayed
    every step after the phases before reaching the doc writer again.
    `run_phase` is left where the run stopped, so `--resume` re-enters that
    stage — what the contract always promised."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "blocked",
                            "summary": "a survey never came back"}),
        ]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert not r1.script
        state = load_state(slice_dir)
        assert state["run_phase"] == "docs", (
            "the stage the run stopped in, not `bailed`")
        assert len(state["bailouts"]) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())["reason"] \
            == "blocked"

        r2 = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == [
            "doc-writer", "test-agent"], "no second review"
        assert r2.sweep_calls == []
        assert load_state(slice_dir)["run_phase"] == "done"


def test_a_bail_in_the_test_stage_resumes_into_the_test_phase():
    """The same re-entry one stage later: a bail in Acceptance resumes into
    Acceptance, on the full test run and the docs it has."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [role for role, *_ in r2.spawned] == ["test-agent"]
        assert r2.sweep_calls == []


def test_status_says_a_run_bailed():
    """bailout.json is unlinked at every run's start, so one present means
    this run stopped in the stage run_phase names."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "no cluster"}),
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3

        class Args:
            pass

        args = Args()
        args.slice_dir = str(slice_dir)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance (bailed)" in out.getvalue()
        (slice_dir / "bailout.json").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            detached_run.cmd_status(args)
        assert "run_phase=acceptance  " in out.getvalue()
        assert "(bailed)" not in out.getvalue()


# -- preconditions ------------------------------------------------------------

def test_missing_plan_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").unlink()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_dirty_worktree_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.dirty = " M some/file.py"
        assert run_to_exit(r) == 2


def test_existing_state_requires_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text("{}")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 2


def test_assert_agents_reports_missing_definitions():
    """The definitions ship with the plugin, so an incomplete agents/ dir means
    a broken install — not something the target repo can supply."""
    with tempfile.TemporaryDirectory() as tmp:
        agents = Path(tmp) / "agents"
        agents.mkdir(parents=True)
        for role in ("code-writer", "code-reviewer"):
            (agents / f"{role}.md").write_text("---\nname: x\n---\n")
        loop = RunLoop.__new__(RunLoop)
        with patched(kc_session, AGENTS_DIR=agents):
            try:
                loop._assert_agents()
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("missing agents must exit 2")


def test_every_required_agent_ships_with_the_plugin():
    """REQUIRED_AGENTS and the shipped agents/ dir must not drift apart — a
    role added to one without the other bails every run at dispatch time."""
    loop = RunLoop.__new__(RunLoop)
    loop._assert_agents()


# -- dry run ------------------------------------------------------------------

def test_dry_run_lists_phases_and_validates_targets(capsys=None):
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Done already", PROJECT, done=True)
            + "\n" + phase_section("2", "Component work", PROJECT)
            + "\n" + phase_section("3", "Chart work", "../Sibling"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                raise AssertionError(
                    f"dry run must pass, exited {e.code}") from None
        text = out.getvalue()
        assert "3 phase(s)" in text
        assert "P1  DONE" in text
        assert f"target={PROJECT} [project]" in text
        assert "target=../Sibling [sibling]" in text
        assert str(sib) in text
        # nothing written: no state.json, so no `target_roots` either
        assert not (slice_dir / "state.json").exists()


def test_a_dry_run_names_the_spec_check_as_a_spec_repo_phases_gate():
    check = (f"python3 {plugin_install.TOOLS_DIR / 'spec_check.py'} --base <the "
             "phase's base> <its worktree>")
    for manifest, gate in ((False, check),
                           (True, f"{check}, then kc project test")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            if manifest:
                gated_specs(tmp)
            specs = specs_phase(slice_dir, tmp)
            loop = RunLoop(slice_dir, resume=False)
            loop._spec_root = specs
            rc_, out, err = dry_run_from(loop, repo)
            assert rc_ == 0, err
            assert f"target=../specs [sibling]  root={specs}  gate: {gate}\n" \
                in out


def test_dry_run_flags_bad_targets():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "X", "nosuch"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("bad target must exit 2")
        assert "target=INVALID" in out.getvalue()
        assert "neither a `kc project list` component" in err.getvalue()


def test_dry_run_accepts_a_target_a_phase_creates():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stand it up", PROJECT,
                            body="Creates: newcomp\n")
            + "\n" + phase_section("2", "Use it", "newcomp")
            + "\n" + phase_section("3", "Its own target", "othercomp",
                                   body="Creates: othercomp\n"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                raise AssertionError(
                    f"declared components must pass, exited {e.code}"
                ) from None
        text = out.getvalue()
        assert "target=newcomp [project]  (created by P1)" in text
        assert "target=othercomp [project]  (created by P3)" in text
        assert "INVALID" not in text


def dry_run_of(tmp, *sections, mine=(PROJECT,), **siblings):
    """(exit code, stdout, stderr) of a dry run over `sections` in tmp/repo,
    whose components are `mine`, beside a sibling per keyword, whose
    components are its value (None: it has no manifest)."""
    for name, components in siblings.items():
        make_sibling(tmp, name=name, manifest=components is not None)
    slice_dir, _ = make_slice(tmp, repo=False)
    (slice_dir / "plan.md").write_text(creating_plan(*sections))
    root = dry_run_repo(tmp)
    (root / ".git").mkdir()
    lists = {name: c for name, c in siblings.items() if c is not None}
    with patched(kc_environment, load_project_dirs=kc_lists(repo=mine, **lists)):
        return dry_run_from(RunLoop(slice_dir, resume=False), root)


def test_dry_run_refuses_a_created_target_another_repo_already_has():
    """3DHouse slice 001 (AIWF-332): P1 generates the app and its `root`,
    and the deploy repo beside it already had a `root`. All three phases on
    `root` resolved there, and the dry run exited 0."""
    def plan(target):
        return [phase_section("1", "Generate the app", target,
                              body="Creates: root\n"),
                phase_section("2", "Render the template", target),
                phase_section("3", "Chart", "../Deploy"),
                phase_section("5", "Serve it", target)]

    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_of(tmp, *plan("root"), Deploy=["root"])
        repo, deploy = Path(tmp) / "repo", Path(tmp) / "Deploy"
        assert code == 2
        assert out.count("target=INVALID") == 3
        assert f"target=root [project]  root={deploy}" not in out
        assert f"target=../Deploy [sibling]  root={deploy}" in out
        assert (f"phase P1: Target `root` is already a component of {deploy}, "
                f"and it declares `Creates: root` in {repo}.") in err
        for pid in ("P2", "P5"):
            assert (f"phase {pid}: Target `root` is already a component of "
                    f"{deploy}, and phase P1 declares `Creates: root` in "
                    f"{repo}.") in err
        assert err.count("`Target: ../repo` or `Target: ../Deploy`.") == 3
    # the way out the message gives
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_of(tmp, *plan("../repo"), Deploy=["root"])
        assert code == 0, err
        assert out.count(f"root={Path(tmp) / 'repo'}  gate: kc project test"
                         ) == 3


def test_dry_run_holds_a_created_target_against_the_repo_creating_it():
    """What passes and what does not, by the repo the declaring phase
    creates the component in (AIWF-332)."""
    def verdict(*sections, **repos):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = dry_run_of(tmp, *sections, **repos)
            return code, (out + err).replace(f"{tmp}/", "")

    def stand_up(name, target="../New", pid="1", **kwargs):
        return phase_section(pid, "Stand it up", target,
                             body=f"Creates: {name}\n", **kwargs)

    def use(name, pid="2"):
        return phase_section(pid, "Use it", name)

    # a sibling's first manifest declares its `root`; `Target: root` is this
    # repo's own all the same (plan-template.md)
    code, said = verdict(stand_up("root"), use("root"),
                         mine=[PROJECT, "root"], New=None, Deploy=["root"])
    assert code == 0, said
    assert "target=root [project]  root=repo" in said
    # created in a sibling and registered there since: the same repo
    for done in (True, False):
        code, said = verdict(stand_up("lib", done=done), use("lib"),
                             New=["root", "lib"])
        assert code == 0, said
        assert "target=lib [project]  root=New" in said
    # created in a sibling while another has it
    code, said = verdict(stand_up("lib"), use("lib"), New=["root"],
                         Other=["lib"])
    assert code == 2
    assert ("phase P2: Target `lib` is already a component of Other, and "
            "phase P1 declares `Creates: lib` in New.") in said
    # created in a sibling while this repo has it: P2 may mean either, and
    # a phase before the creating one means this repo's
    code, said = verdict(use("lib", pid="0"), stand_up("lib"), use("lib"),
                         mine=["lib"], New=None)
    assert code == 2
    assert "target=lib [project]  root=repo" in said
    assert "phase P0:" not in said
    assert ("phase P2: Target `lib` is already a component of repo, and "
            "phase P1 declares `Creates: lib` in New.") in said
    # several siblings have it: one more must not make a refused plan pass
    code, said = verdict(stand_up("root", target="root"), New=["root"],
                         Other=["root"])
    assert code == 2
    assert ("phase P1: Target `root` is already a component of New and "
            "Other, and it declares `Creates: root` in repo.") in said
    assert "`Target: ../repo` or `Target: ../New` or `Target: ../Other`" \
        in said
    # the declaring phase comes later: the name means the sibling's until
    # then, and this repo's from then on
    code, said = verdict(use("root", pid="1"),
                         stand_up("root", target=PROJECT, pid="2"),
                         New=["root"])
    assert code == 2
    assert "phase P1:" in said and "phase P2 declares" in said
    # two phases create one, here and in a sibling: the name will be this
    # repo's, which shadows the sibling's
    code, said = verdict(stand_up("root", target="../repo"),
                         stand_up("root", pid="2"), use("root", pid="3"),
                         New=None, Deploy=["root"])
    assert code == 2
    assert ("phase P3: Target `root` is already a component of Deploy, and "
            "phase P1 declares `Creates: root` in repo.") in said
    # declared through a component an earlier phase creates
    code, said = verdict(stand_up("lib"),
                         stand_up("tools", target="lib", pid="2"),
                         use("tools", pid="3"), New=["root"],
                         Other=["tools"])
    assert code == 2
    assert ("phase P3: Target `tools` is already a component of Other, and "
            "phase P2 declares `Creates: tools` in New.") in said


def test_dry_run_accepts_every_component_a_phase_creates():
    """A monorepo's generation adds `root`, `backend` and `frontend`, and a
    later phase targets the one it works on (AIWF-332)."""
    for body in ("Creates: root\nCreates: backend\nCreates: frontend\n",
                 "Creates: root, backend, frontend\n"):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = dry_run_of(
                tmp, phase_section("1", "Generate the app", "root", body=body),
                phase_section("2", "The API", "backend"),
                phase_section("3", "The page", "frontend"))
        assert code == 0, err
        for name in ("root", "backend", "frontend"):
            assert f"target={name} [project]  (created by P1)" in out


def test_dry_run_flags_a_component_a_done_phase_never_created():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stood it up", PROJECT, done=True,
                            body="Creates: newcomp\n")
            + "\n" + phase_section("2", "Use it", "newcomp"))
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("a false `Creates:` claim must exit 2")
        assert "target=INVALID" in out.getvalue()
        assert "declared `Creates:` by phase P1" in err.getvalue()


def test_a_dry_run_gates_a_manifest_less_repo_from_the_phase_that_adds_one():
    """`Creates:` on a phase of a repo with no manifest is the phase writing
    it, and the gate is read at gate time: that phase and every later one in
    the repo print the gate they will run. A DONE claimer, or one after the
    phase, gates nothing (AIWF-77)."""
    with tempfile.TemporaryDirectory() as tmp:
        make_sibling(tmp, manifest=False)
        make_sibling(tmp, name="Bare", manifest=False)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Stood up", "../Bare", done=True,
                            body="Creates: root\n")
            + "\n" + phase_section("2", "Bootstrap", "../Sibling",
                                   body="Creates: root\n")
            + "\n" + phase_section("3", "Build on it", "../Sibling")
            + "\n" + phase_section("4", "Before its claim", "../Bare")
            + "\n" + phase_section("5", "Late claim", "../Bare",
                                   body="Creates: root\n"))
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                      dry_run_repo(tmp))
    assert code == 0, err
    gates = [ln.split("gate: ", 1)[1] for ln in out.splitlines()
             if "gate: " in ln]
    assert gates == [
        "kc project test (gated once P2 adds the manifest)",
        "kc project test (gated once P2 adds the manifest)",
        "(no deterministic gate)",
        "kc project test (gated once P5 adds the manifest)",
    ]


# /dev:plan-slice leaves its session in the spec repo, and a dry run from
# there asked kc about a repo with no manifest: a warning, then every
# component Target of a valid plan reported as a plan problem (AIWF-9).

def code_repo(tmp, name="code", spec_repo="../specs"):
    """A code repo beside make_slice's spec tree — a checkout with a kc
    manifest whose `.aiworkflowrc` names `spec_repo`."""
    root = Path(tmp) / name
    (root / ".git").mkdir(parents=True)
    (root / ".kubecoder").mkdir()
    (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
    (root / ".aiworkflowrc").write_text(
        rc().replace('"../specs"', f'"{spec_repo}"'))
    return root


def test_a_dry_run_from_the_spec_repo_resolves_in_its_code_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False)
        code = code_repo(tmp)
        code_repo(tmp, name="elsewhere", spec_repo="../otherspecs")
        unconfigured = code_repo(tmp, name="unconfigured")
        (unconfigured / ".aiworkflowrc").write_text("not = [toml\n")
        loop = RunLoop(slice_dir, resume=False)
        rc_, out, err = dry_run_from(loop, Path(tmp) / "specs")
        assert rc_ == 0, err
        assert f"targets resolve in {code}:" in out
        assert f"target={PROJECT} [project]  root={code}" in out
        assert loop.repo_root == code


def test_a_dry_run_that_finds_no_code_repo_stops_with_the_one_instruction():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False, phases=[
            ("1", "First"), ("2", "Second", "other")])
        code_repo(tmp, name="elsewhere", spec_repo="../otherspecs")
        rc_, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                     Path(tmp) / "specs")
        assert rc_ == 2
        assert "run from the code repo that holds .kubecoder/project.yaml" \
            in err
        assert "no code repo beside" in err
        assert "INVALID" not in out and "plan problems" not in err


def test_a_dry_run_whose_spec_repo_serves_two_code_repos_names_both():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False)
        one, two = code_repo(tmp, name="one"), code_repo(tmp, name="two")
        rc_, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                     Path(tmp) / "specs")
        assert rc_ == 2
        assert "run from the code repo that holds .kubecoder/project.yaml" \
            in err
        assert str(one) in err and str(two) in err
        assert "INVALID" not in out


def test_dry_run_prints_the_push_order_and_refuses_one_that_leaves_a_repo_out():
    """The plan loop holds its writer's plan to the dry run."""
    for order, code, out, err in (
            ("- ../Deploy — its key first\n- app", 0,
             ("push 1  root=", "push 2  root="), ""),
            ("- by hand — the first deploy", 0,
             ("by the acceptance session: the first deploy",), ""),
            ("- app", 2, ("push 1  root=",),
             "the push order leaves out"),
            ("- ../Deploy soon", 2, (), "is no row of the push order")):
        with tempfile.TemporaryDirectory() as tmp:
            make_sibling(tmp, name="Deploy")
            root = dry_run_repo(tmp)
            (root / ".git").mkdir()
            (root / ".aiworkflowrc").write_text(rc())
            slice_dir, _ = make_slice(tmp, repo=False)
            sh(Path(tmp) / "specs", "init", "-q")
            (slice_dir / "plan.md").write_text(
                f"# plan\n\n## Push order\n\n{order}\n\n"
                + phase_section("1", "Here") + "\n"
                + phase_section("2", "There", "../Deploy"))
            got, said, wrong = dry_run_from(
                RunLoop(slice_dir, resume=False), root)
            assert got == code, (order, said, wrong)
            assert all(line in said for line in out) and err in wrong, wrong


def test_dry_run_names_a_repo_whose_push_no_check_reads():
    """Told, and no plan problem: what is checked is the project's to name."""
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        for unread in ({root: "`[delivery]` has no entry for it"}, {}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), patched(
                    run_loop.delivery, unread=lambda *a, u=unread: u):
                run_loop.cmd_dry_run(loop)
            assert (f"  unchecked  root={root}  `[delivery]` has no entry for "
                    "it: its push goes out with no check read"
                    in out.getvalue()) is bool(unread)


# -- a question's document and its renders ------------------------------------

def test_a_writers_question_is_rendered_as_the_document_to_register():
    """Decision 4: a question verdict's options and recommendation make a
    decision; without them it is a question; options asks.py refuses are
    said in the body, never dropped."""
    for verdict, block in (
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", {"label": "Basic", "line": "one header"}],
              "recommend": "OIDC"},
             "```decision id=D1\noptions:\n  - OIDC\n  - Basic: one header\n"
             "recommend: OIDC\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?"},
             "```question id=Q1\n```"),
            ({"outcome": "question", "summary": "Which auth scheme?",
              "options": ["OIDC", "OIDC"]},
             "```question id=Q1\n```")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict)], repo_root=repo)
            assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            document = Path(bail["document"])
            assert document == slice_dir / "asks" / "1-run-question.md"
            assert load_state(slice_dir)["bailouts"][-1]["document"] == str(document)
            doc = document.read_text()
            assert "## The code-writer's question in P1\n\nWhich auth scheme?" in doc
            assert block in doc, doc
            assert ("The run of slice 074 stopped in P1 on a writer's question "
                    "only you can answer.") in doc
            if verdict.get("options") == ["OIDC", "OIDC"]:
                assert "The options it gave:\n\n- OIDC\n- OIDC" in doc


def test_a_question_whose_document_cannot_be_written_still_stops():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "question",
                                                      "summary": "which?"})],
                         repo_root=repo)

        def refuse(*a, **kw):
            raise asks_checks.AskError("no")
        with patched(run_questions, render_question_document=refuse):
            assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())["document"] is None
        assert "the question's document was not written: no" in \
            (slice_dir / "log.txt").read_text()


def test_a_writers_question_attaches_its_renders_to_its_document():
    """The renders kept go into bailout.json and the bail's row as
    `attach`, the document's ask names them, `wait` prints a line per file
    after `document:`, and the ones dropped are in the log."""
    verdict = {"outcome": "question", "summary": "Ship the new header?",
               "options": ["Ship it", "Keep the old one"],
               "recommend": "Ship it",
               "renders": ["renders/P1/before.png", "renders/P1/after.webp",
                           "renders/P2/elsewhere.png", "renders/P1/gone.png"]}

    def draw(loop):
        for name in ("P1/before.png", "P1/after.webp", "P2/elsewhere.png"):
            path = loop.slice_dir / "renders" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x89PNG")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", verdict, draw)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        kept = ["renders/P1/before.png", "renders/P1/after.webp"]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == kept
        assert bail["document"] and bail["reason"] == "operator_question"
        assert load_state(slice_dir)["bailouts"][-1]["attach"] == kept
        doc = Path(bail["document"]).read_text()
        assert ("Ship the new header?\n\nOpen the renders attached to this "
                "document before you answer: `renders/P1/before.png` and "
                "`renders/P1/after.webp`.") in doc
        assert "```decision id=D1\n" in doc
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] a render the question lists is not attached — "
                "renders/P2/elsewhere.png: not inside renders/P1/") in log
        assert ("[P1] a render the question lists is not attached — "
                "renders/P1/gone.png: no such file") in log
        assert ("[P1] the question attaches 2 render(s): "
                "renders/P1/before.png, renders/P1/after.webp") in log
        assert detached_run._ended_lines(4, slice_dir) == [
            "ended: exit 4", "reason: operator_question (P1)",
            f"document: {bail['document']}",
            f"attach: {os.path.abspath(slice_dir / kept[0])}",
            f"attach: {os.path.abspath(slice_dir / kept[1])}",
            f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}"]
    # one render is said in the singular; none leaves the body as it was
    assert run_questions.renders_sentence(["renders/P1/a.png"]) == (
        "Open the render attached to this document before you answer: "
        "`renders/P1/a.png`.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", dict(
            verdict, renders=["renders/P1/gone.png"]))], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()
        assert not [ln for ln in detached_run._ended_lines(4, slice_dir)
                    if ln.startswith("attach:")]


def test_the_doc_writers_question_attaches_no_renders():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "renders" / "P1").mkdir(parents=True)
        (slice_dir / "renders" / "P1" / "a.png").write_bytes(b"x")
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"],
            ("doc-writer", {"outcome": "question", "summary": "Which page?",
                            "renders": ["renders/P1/a.png"]})],
            repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["phase"] is None and bail["attach"] == []
        assert "Open the render" not in Path(bail["document"]).read_text()


# -- a run role's action (AIWF-266) -------------------------------------------
#
# The code-writer and the test agent hand back `action` for an act outside
# the run: the run bails `run_action`, exit 4, and its document's ask is an
# `action` whose Done carries the paste-back.

def test_a_code_writers_action_bails_run_action_with_an_action_ask():
    cases = (
        ({"outcome": "action", "summary": "Run `terraform plan` in infra/.",
          "paste_back": "the plan's\n  summary line"},
         "## The code-writer's action in P1\n\nRun `terraform plan` in "
         "infra/.\n\n**What to paste back:** the plan's summary line"),
        ({"outcome": "action", "summary": "Rotate the key in the vault."},
         "## The code-writer's action in P1\n\nRotate the key in the vault."),
        ({"outcome": "action", "summary": "", "paste_back": " "},
         "## The code-writer's action in P1\n\n(the code-writer gave no "
         "text)"))
    for verdict, said in cases:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict)],
                             repo_root=repo)
            assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "run_action" and bail["question"] is True
            assert bail["phase"] == "1"
            assert bail["details"] == verdict["summary"]
            document = Path(bail["document"])
            assert document == slice_dir / "asks" / "1-run-action.md"
            doc = document.read_text()
            assert "Slice 074: an action from the run" in doc
            assert said + "\n\n```action id=A1\n```" in doc, doc
            assert ("The run of slice 074 stopped in P1 on an action that has "
                    "to be done outside the run. Once it is done, what you "
                    "paste back with Done goes into plan.md's rulings, and "
                    "the run resumes where it stopped: the role after it "
                    "reads it there.") in doc.replace("\n", " ")
            if not verdict.get("paste_back", "").strip():
                assert "What to paste back" not in doc
            state = load_state(slice_dir)
            # an action at the executor stage leaves no review-stage marker
            assert "run_action" not in state["phases"]["1"]
            assert state["why_next"] == {"P1": step_lists.ACTION_WHY}


def test_a_code_writers_action_attaches_its_renders_as_a_question_does():
    verdict = {"outcome": "action", "summary": "Check the header on staging.",
               "paste_back": "yes or no",
               "renders": ["renders/P1/header.png", "renders/P1/gone.png"]}

    def draw(loop):
        path = loop.slice_dir / "renders" / "P1" / "header.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", verdict, draw)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "run_action"
        assert bail["attach"] == ["renders/P1/header.png"]
        doc = Path(bail["document"]).read_text()
        assert ("Check the header on staging.\n\nOpen the render attached to "
                "this document before you answer: `renders/P1/header.png`."
                "\n\n**What to paste back:** yes or no") in doc
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] a render the action lists is not attached — "
                "renders/P1/gone.png: no such file") in log
        assert "[P1] the action attaches 1 render(s)" in log


def test_a_test_agents_action_bails_run_action_and_its_resume_reruns_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "renders" / "P1").mkdir(parents=True)
        (slice_dir / "renders" / "P1" / "a.png").write_bytes(b"x")
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "action",
                                  "summary": "Run the plan Job at abc123.",
                                  "paste_back": "its last line",
                                  "renders": ["renders/P1/a.png"]})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "run_action" and bail["question"] is True
        assert bail["phase"] is None and bail["attach"] == []
        doc = Path(bail["document"]).read_text()
        assert ("## The test agent's action\n\nRun the plan Job at abc123."
                "\n\n**What to paste back:** its last line\n\n"
                "```action id=A1\n```") in doc, doc
        assert "Open the render" not in doc
        assert ("The run of slice 074 stopped on an action that has to be "
                "done outside the run.") in doc.replace("\n", " ")
        state = load_state(slice_dir)
        assert state["run_phase"] == "acceptance"
        assert state["why_next"] == {"acceptance": step_lists.ACTION_WHY}

        # The paste-back is in plan.md's rulings; the resume re-runs
        # Acceptance, its round opening on the action it follows.
        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        assert [s[0] for s in r2.spawned] == ["test-agent"]
        state = load_state(slice_dir)
        assert state["test_rounds"] == 2
        assert whys(state)["acceptance-2"] == step_lists.ACTION_WHY
        assert not state["why_next"]


def test_a_fix_phases_writer_action_resumes_into_its_writer_round():
    """A fix phase's writer `action` stops the run as any phase's does: the
    resume goes straight to its writer round, the review report its input,
    and the round's why follows the action."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps"},
                   write_review_file("# Review r1\n\nfindings\n")),
                  ("code-writer", {"outcome": "action",
                                   "summary": "Read the mount point off the "
                                              "node.",
                                   "paste_back": "the path"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"]) == ("run_action", "2")

        script2 = [("code-writer", {"outcome": "done",
                                    "summary": "paste-back applied"}),
                   V["review_signoff"], *TAIL]
        r2 = ScriptedLoop(slice_dir, script2, resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P2")
        assert run_to_exit(r2) == 0 and not r2.script
        assert r2.spawned[0][:2] == ("code-writer", "2")
        assert "code_review_r1.md" in r2.prompts[0][1]
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        assert step_lists.ACTION_WHY in whys(state).values()


def _git_in(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_the_run_removes_a_scratch_clone_with_nothing_of_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bare = root / "remote.git"
        _git_in(root, "init", "--bare", "-b", "main", str(bare))
        clones = {}
        for name in ("Clean", "Ahead", "Dirty"):
            clone = root / "scratch" / name
            _git_in(root, "clone", str(bare), str(clone))
            _git_in(clone, "config", "user.email", "t@t")
            _git_in(clone, "config", "user.name", "t")
            (clone / "f").write_text(name)
            _git_in(clone, "add", "f")
            _git_in(clone, "commit", "-m", name)
            clones[name] = clone
        _git_in(clones["Clean"], "push", "origin", "HEAD:refs/heads/clean")
        _git_in(clones["Clean"], "fetch", "origin")
        (clones["Dirty"] / "f").write_text("changed")
        _git_in(clones["Dirty"], "push", "origin", "HEAD:refs/heads/dirty")
        _git_in(clones["Dirty"], "fetch", "origin")
        assert loop_git.scratch_clone_findings(clones["Clean"]) == []
        assert loop_git.scratch_clone_findings(clones["Ahead"]) == [
            "1 commit(s) on its branches are on no remote"]
        assert loop_git.scratch_clone_findings(clones["Dirty"]) == [
            "its tree has changes"]

        slice_dir, repo = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        loop = ScriptedLoop(slice_dir, [], repo_root=repo)
        loop.state = {"scratch_clones_reported": [str(c) for c in clones.values()]}
        for clone in clones.values():
            close_out_store.append_entry(
                slice_dir, "event", f"The driver left a scratch clone at {clone} "
                f"(`Target: github:acme/{clone.name}`)", "b", consequence="none")
        loop._remove_scratch_clones()
        assert not clones["Clean"].exists()
        assert clones["Ahead"].is_dir() and clones["Dirty"].is_dir()
        notes = {e["headline"].split("scratch/")[1].split(" ")[0]:
                 " ".join(e["notes"][-1]["text"])
                 for e in json.loads((slice_dir / "close-out.json").read_text())["entries"]}
        assert notes["Clean"].startswith("Removed by the run loop at the run's end")
        assert notes["Ahead"] == ("Left in place at the run's end: 1 commit(s) on its "
                                  "branches are on no remote.")
        assert notes["Dirty"] == "Left in place at the run's end: its tree has changes."


# -- the skills a plan names (AIWF-56) ----------------------------------------
#
# Every role is spawned without the Skill tool, and the plans of Ansible 046
# and 056 and DHCPApp 001 named `kubecoder:jenkins-pipelines` for the work:
# their writers spent turns finding it on disk, among seven cached versions.

SKILL_HEADER = ("\nSkills this phase names. This session has no Skill tool: "
                "each skill is the\nfile named here — read it before the work "
                "it governs.\n")


def by_phase(loop):
    """(role, phase id, prompt) per dispatch, in order."""
    return [(s[0], s[1], p) for s, (_, p) in zip(loop.spawned, loop.prompts,
                                                  strict=True)]


def test_a_skill_the_phase_names_reaches_its_writer_rounds_and_the_review():
    """The executor and gate-fix rounds of the phase whose section names the
    skill carry its installed file; so does the slice review that reads
    that phase, and the fix phase appended on its Target, which names the
    skill in its section. The next phase, which names none, is dispatched
    as it always was."""
    with tempfile.TemporaryDirectory() as tmp:
        path, kc = skills_installed(tmp, "jenkins-pipelines")
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "The Jenkinsfile",
                          body="Load the `kubecoder:jenkins-pipelines` skill "
                               "before writing the file.\n"),
            ("2", "The rest")])
        script = [V["exec_done"], FIXER_ISSUES,           # executor, fixer,
                  V["exec_done"],                         # gate fix
                  V["exec_done"],                         # P2
                  V["review_issues"], V["exec_done"],     # review 1, P3
                  V["review_signoff"], *TAIL]             # review 2
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert run_to_exit(r) == 0 and not r.script
        line = (SKILL_HEADER + "- `kubecoder:jenkins-pipelines`: "
                f"{skill_md(kc, 'jenkins-pipelines')}\n")
        named = [(role, p) for role, pid, p in by_phase(r) if pid == "1"]
        assert [role for role, _ in named] == [
            "code-writer", "test-fixer", "code-writer"]
        for role, prompt in named:
            # the gate's test-fixer reads the phase's section, not its skills
            assert prompt.count(line) == (role != "test-fixer"), role
        for role, pid, prompt in by_phase(r):
            if pid == "2":
                assert "Skills this phase names" not in prompt, (role, pid)
        fix = next(p for role, pid, p in by_phase(r)
                   if pid == "3" and role == "code-writer")
        assert line in fix
        reviews = reviews_of(r)
        assert len(reviews) == 2
        assert all("`kubecoder:jenkins-pipelines`: " in p for p in reviews)
        assert "`kubecoder:jenkins-pipelines`" in \
            plan_phases.phase_section_text((slice_dir / "plan.md").read_text(),
                                           "3")
        log = (slice_dir / "log.txt").read_text()
        assert log.count("[P1] skills named — kubecoder:jenkins-pipelines\n") \
            == 2
        assert "[P2] skills named" not in log
        assert log.count("[slice review] skills named — "
                         "kubecoder:jenkins-pipelines") == 2


def test_a_skill_the_plans_own_text_names_reaches_every_phase():
    """Text outside every phase section — the rulings above the phases, a
    not-in-scope below them — is every phase's; a phase's own section is its
    alone, and a skill its plugin lacks is said once, not searched for."""
    with tempfile.TemporaryDirectory() as tmp:
        path, kc = skills_installed(tmp, "jenkins-pipelines", "kubecoder-api")
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "First"),
            phase_section("2", "Second",
                          body="Mind `kubecoder:no-such` here.\n")])
        plan = slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n",
            "## Requirements / rulings\n\n- R1. Every Jenkinsfile follows "
            "`kubecoder:jenkins-pipelines`.\n\n## Phases\n")
            + "\n## Not in scope\n\n- The `kubecoder:kubecoder-api` client.\n")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert run_to_exit(r) == 0 and not r.script
        jenkins = ("- `kubecoder:jenkins-pipelines`: "
                   f"{skill_md(kc, 'jenkins-pipelines')}\n")
        api = f"- `kubecoder:kubecoder-api`: {skill_md(kc, 'kubecoder-api')}\n"
        missing = ("- `kubecoder:no-such`: the installed kubecoder plugin has "
                   "no such skill — work without it, and do not search for "
                   "it.\n")
        want = {"1": SKILL_HEADER + jenkins + api,
                "2": SKILL_HEADER + jenkins + missing + api}
        dispatched = [(role, pid, p) for role, pid, p in by_phase(r)
                      if role == "code-writer"]
        assert len(dispatched) == 2
        for role, pid, prompt in dispatched:
            assert want[pid] in prompt, (role, pid)
        # the slice review reads both phases, and every skill they name
        [review] = reviews_of(r)
        assert jenkins in review and api in review and missing in review
        log = (slice_dir / "log.txt").read_text()
        assert ("[P2] skills named — kubecoder:jenkins-pipelines, "
                "kubecoder:no-such (not installed), kubecoder:kubecoder-api"
                in log)


def test_a_plan_naming_no_skill_dispatches_as_it_always_did():
    """A backticked ref, this plugin's own skill and a bare name are no
    skill to point at: no line, and nothing logged."""
    with tempfile.TemporaryDirectory() as tmp:
        path, _ = skills_installed(tmp, "jenkins-pipelines")
        slice_dir, repo = make_slice(tmp, phases=[phase_section(
            "1", "First",
            body="Rebase on `origin:main`, run `dev:run-slice`, and mind "
                 "kubecoder:jenkins-pipelines.\n")])
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        with patched(plugin_install, INSTALLED_PLUGINS=path):
            assert run_to_exit(r) == 0 and not r.script
        assert len(r.prompts) == len(script)
        for role, prompt in r.prompts:
            assert "Skills this phase names" not in prompt, role
        assert "skills named" not in (slice_dir / "log.txt").read_text()


# -- a gate that meets a missing tool or service ------------------------------

def test_a_sweep_row_that_meets_a_missing_tool_is_unrunnable_not_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = MissingToolLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                        *TAIL],
                            repo_root=repo,
                            sweep_rcs={(PROJECT, "build"): 1})
        assert run_to_exit(r) == 0
        sweep = load_state(slice_dir)["gate_sweep"]
        build = next(row for row in sweep["results"]
                     if row["verb"] == "build")
        assert build["outcome"] == "unrunnable" and build["green"] is False
        assert build["tool"] == "aac-tools"
        assert sweep["outcome"] == "green"
        # nothing else ran green: the sweep proved nothing, never red
        block = sweep_block_of(r, {**sweep, "results": [build]})
        assert run_loop.SWEEP_STANCE_NONE in block
        assert "GREEN-STANCE" not in block
        [review] = reviews_of(r)
        assert (f"{PROJECT} build → UNRUNNABLE (tool missing) — cexec tool "
                "`aac-tools` is not in this environment") in review
        assert "An UNRUNNABLE row did not run" in review
        row = next(h for h in load_state(slice_dir)["history"]
                   if h["role"] == "sweep")
        assert "1 unrunnable — tool missing" in row["summary"]


def test_a_doc_gate_command_that_meets_a_missing_tool_is_unrunnable():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        calls = []

        def fake_exec(argv, log_file):
            calls.append(argv[2])
            if argv[2] == "lint":
                log_file.write(CEXEC_MISSING)
                return 1
            # a later red that is not the tool's is still red
            log_file.write("ordinary failure\n")
            return 1 if argv[2] == "test" else 0

        loop._doc_gate_exec = fake_exec
        passed, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert calls == ["lint", "build", "test"], "lint was not fail-fast"
        assert not passed
        text = log_path.read_text()
        assert "→ UNRUNNABLE: cexec tool `aac-tools`" in text
        calls.clear()

        def only_the_tool(argv, log_file):
            calls.append(argv[2])
            if argv[2] != "lint":
                return 0
            log_file.write(CEXEC_MISSING)
            return 1

        loop._doc_gate_exec = only_the_tool
        passed, _ = loop._run_doc_gate({"gate_runs": 1})
        assert passed and calls == ["lint", "build", "test"]
        assert loop.state["history"][-1]["outcome"] == "green"


# -- a tool container lost, and the gates beyond the phase gate (AIWF-259) ------
#
# PilotApp slice 066's sweep row read `PilotApp/frontend test → RED
# (reproduced)` when the modern-app tool container had died at its 8Gi limit:
# the loop-tail sweep, the doc gate and the wrap-up gate never asked, and kc
# keeps no termination for a tool container — cexec's lost-connection line at
# the end of the command's output is its one sign. Every gate now reads both,
# and a killed sweep row names the kill and is not re-run.

def test_a_lost_tool_on_the_merge_base_is_no_measurement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        log_path = Path(tmp) / "base.log"

        def lost(argv, cwd, log_file, env=None):
            log_file.write(LOST_LINE)
            return 1

        r._base_exec = lost
        with open(log_path, "w") as log_file:
            assert r._base_cmd("kc project test", repo, "abc123", log_file,
                               log_path) == "oom_killed"
        assert ("on the merge base: cut short by a service killed for memory "
                "or a tool container lost") in log_path.read_text()
        r._base_exec = lambda argv, cwd, log_file, env=None: 1
        with open(log_path, "w") as log_file:
            assert r._base_cmd("kc project test", repo, "abc123", log_file,
                               log_path) == "red"


class SweepPrintsLoop(SweepRunLoop):
    """SweepRunLoop whose sweep runs print `prints[(component, verb)]` after
    their exit line, the phase gate's printing nothing more; `services` is
    the describe's answer for `describing(lambda: loop.services)`."""

    def __init__(self, slice_dir, script, prints=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.prints = dict(prints or {})
        self.services = []

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if self._sweeping and (text := self.prints.get((argv[4], argv[2]))):
            log_file.write(text)
        return rc_


def kills_postgres(loop, limit="512Mi"):
    """A sweep step: postgres is OOM-killed at `limit` while the suite runs,
    and the suite goes red."""
    def step():
        loop.services = [oom_entry(kc_time(datetime.now(run_loop.UTC)),
                                   limit=limit)]
        return 1
    return step


def test_a_sweep_row_a_service_kill_cut_short_names_it_and_is_not_rerun():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo)
        r.sweep_steps[(PROJECT, "test")] = [kills_postgres(r), 1]
        asked = []
        with describing(lambda: r.services, asked):
            sweep, out = run_sweep(r, repo)
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        assert r.sweep_argvs.count(test_argv) == 1, "no re-run"
        assert asked == ["services"], "only the red row asked"
        row = sweep_row(sweep, PROJECT)
        assert row["outcome"] == "red" and sweep["outcome"] == "red"
        assert row["killed"] == [{"name": "postgres", "kind": "service",
                                  "memoryLimit": "512Mi"}]
        assert "rerun" not in row and row["artifacts"] == []
        assert (f"full test run r1 → RED (repo/{PROJECT} test (postgres OOMKilled "
                "at 512Mi))") in out
        assert (f"[full test run] repo/{PROJECT} test → RED: postgres OOMKilled at "
                "512Mi (") in (slice_dir / "log.txt").read_text()
        assert r._row_label(row, "red", None) \
            == "RED: postgres OOMKilled at 512Mi"
        # where kc names no limit, the row names none
        r.sweep_steps[(PROJECT, "test")] = [kills_postgres(r, limit=None)]
        with describing(lambda: r.services):
            sweep, _ = run_sweep(r, repo)
        assert r._row_label(sweep_row(sweep, PROJECT), "red", None) \
            == "RED: postgres OOMKilled"


def test_a_sweep_row_whose_tool_container_was_lost_names_it_everywhere():
    """In a run: the announce, the summary and the bail, which is the
    operator's: no session is dispatched on the red, the review does not
    start, and the record goes, so that the resume runs the suites again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 1]},
                            prints={(PROJECT, "test"): LOST_LINE})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert run_to_exit(r) == 4
        test_argv = ["kc", "project", "test", "--project", PROJECT]
        assert r.sweep_argvs.count(test_argv) == 1, "no re-run"
        state = load_state(slice_dir)
        assert state["gate_sweep"] is None and state["run_phase"] == "sweep"
        summary = next(h for h in state["history"]
                       if h["role"] == "sweep")["summary"]
        assert summary == f"repo/{PROJECT} test (modern-app tool container " \
                          "lost mid-run)"
        assert (f"full test run r1 → RED (repo/{PROJECT} test (modern-app tool "
                "container lost mid-run))") in out.getvalue()
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"]) == ("service_oom_killed",
                                                      True)
        assert "modern-app" in bail["details"]
        assert f"`{APP_TEST}` in {repo}" in bail["details"]


def test_a_killed_sweep_row_under_a_ruling_reads_the_kill():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        row = {"repo": str(repo), "component": PROJECT, "verb": "test",
               "outcome": "red", "green": False, "log": "t.log",
               "killed": [{"name": "postgres", "kind": "service",
                           "memoryLimit": "512Mi"},
                          {"name": "modern-app", "kind": "tool",
                           "memoryLimit": None}]}
        both = ("RED: postgres OOMKilled at 512Mi; modern-app tool container "
                "lost mid-run")
        assert r._row_label(row, "red", None) == both
        ruling = types.SimpleNamespace(why="the operator's", substitute_text="x")
        assert r._row_label(row, "accepted", ruling) \
            == f"{both}, accepted by ruling (the operator's)"
        assert r._row_label(row, "waived", ruling) \
            == f"WAIVED by ruling (ran {both}) — substitute: x (the operator's)"
        assert r._red_name(row) == (f"repo/{PROJECT} test (postgres OOMKilled "
                                    "at 512Mi; modern-app tool container lost "
                                    "mid-run)")
        # the kill stops the run where the rulings leave the row red alone
        ruled = {"commits": {str(repo): "abc123def456"}, "results": [row]}
        assert r._sweep_reds(ruled) == [row]
        r._ruled_rows = lambda results, commits=None: [("accepted", ruling)]
        assert r._sweep_reds(ruled) == []


def test_a_sweep_red_with_no_kill_since_it_began_still_reruns():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 1]})
        # a kill from before the command began is an earlier run's
        r.services = [oom_entry(kc_time(datetime.now(run_loop.UTC)
                                        - timedelta(hours=1)))]
        asked = []
        with describing(lambda: r.services, asked):
            sweep, out = run_sweep(r, repo)
        assert asked == ["services"]
        row = sweep_row(sweep, PROJECT)
        assert "killed" not in row and row["rerun"]["outcome"] == "red"
        assert f"full test run r1 → RED (repo/{PROJECT} test (reproduced))" in out
        assert r._row_label(row, "red", None) == "RED (reproduced)"
    # kc not answering: a warning, and the row as before
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SweepPrintsLoop(slice_dir, [], repo_root=repo,
                            sweep_steps={(PROJECT, "test"): [1, 0]})
        with describing(KC_DOWN):
            sweep, _ = run_sweep(r, repo)
        row = sweep_row(sweep, PROJECT)
        assert "killed" not in row and row["rerun"]["outcome"] == "green"
        assert (f"warning: [full test run] repo/{PROJECT} test's red not checked for a "
                "service killed for memory — `kc env describe --output=json` "
                "failed (rc=1): no pod") in (slice_dir / "log.txt").read_text()


def lost_on_test(argv, log_file):
    """A gate run after the full test run whose `kc project test` loses the
    modern-app tool container; lint and build green."""
    if argv[2] != "test":
        return 0
    log_file.write("> vitest run\n" + LOST_LINE)
    return 1


def test_a_doc_gate_red_whose_container_was_killed_bails_for_the_operator():
    for kill in ("tool", "service"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            loop = RunLoop(slice_dir, resume=False)
            loop.repo_root = repo
            loop.state = {"history": []}
            services = []
            if kill == "tool":
                loop._doc_gate_exec = lost_on_test
            else:
                def kills(argv, log_file, _s=services):
                    if argv[2] != "test":
                        return 0
                    _s.append(oom_entry(kc_time(datetime.now(run_loop.UTC))))
                    return 1
                loop._doc_gate_exec = kills
            with describing(lambda _s=services: _s):
                try:
                    loop._run_doc_gate({"gate_runs": 0})
                except Bailout as e:
                    bail = e
                else:
                    raise AssertionError("a killed doc gate must bail")
            assert (bail.reason, bail.phase, bail.question) \
                == ("service_oom_killed", None, True)
            log_path = slice_dir / "doc_gate_r1.log"
            cmd = f"kc project test --project {PROJECT}"
            assert f"during `{cmd}` (output in {log_path})" in bail.details
            said = ("modern-app tool container lost mid-run" if kill == "tool"
                    else "postgres OOMKilled at 1Gi")
            assert (f"] {said} while `{cmd}` ran — the environment's, not the "
                    "commits': the run stops for the operator") \
                in (slice_dir / "log.txt").read_text()
            assert f"→ RED: {said} — " in log_path.read_text()
    # an accept ruling over the red: accepted, and kc is never asked
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}
        accept = types.SimpleNamespace(why="the operator's")
        loop._covering = lambda rulings, root, component: (
            accept if rulings else None)
        loop._report_ruling = lambda ruling, where: None
        loop._doc_gate_exec = lost_on_test
        asked = []
        with open(slice_dir / "g.log", "w") as log_file, \
                describing([], asked):
            assert loop._doc_gate_cmd(
                ["kc", "project", "test", "--project", PROJECT], "test",
                PROJECT, [(types.SimpleNamespace(kind="accept", verb="test"),
                           None)], log_file, slice_dir / "g.log") == "accepted"
        assert asked == []


class RealDocGateLoop(ScriptedLoop):
    """ScriptedLoop running the driver's own gates after the full test run,
    their kc runs scripted by `doc_exec(argv, log_file) → rc` (all green when
    None); each command run is in `doc_exec_calls`."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, doc_exec=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.doc_exec = doc_exec
        self.doc_exec_calls = []

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.doc_exec_calls.append(" ".join(argv))
        return self.doc_exec(argv, log_file) if self.doc_exec else 0


ALL_DOC_GATE = [f"kc project {verb} --project {PROJECT}"
                for verb in ("lint", "build", "test")]


class LostWrapGateLoop(ScriptedLoop):
    """ScriptedLoop whose red wrap-up gate commands end on cexec's line for
    the modern-app tool container, lost while they ran."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        if rc_:
            log_file.write(LOST_LINE)
        return rc_


def resume_wrap_up(r, slice_dir, repo, *roots, loop=ScriptedLoop, **kw):
    """The resume after a stop inside the wrap-up, on the ref model `r` left:
    the wrap-up's session commits again."""
    r2 = loop(slice_dir, r.script, resume=True, repo_root=repo,
              wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, *roots))], **kw)
    same_repos(r2, r)
    for sha in (W1, SW1):
        r2.fake_git.parents.pop(sha, None)
    return r2


def assert_stopped_in_the_wrap_up(slice_dir):
    """The wrap-up stopped for the operator, neither left out nor decided."""
    bail = json.loads((slice_dir / "bailout.json").read_text())
    assert (bail["reason"], bail["phase"], bail["question"]) \
        == ("service_oom_killed", None, True)
    state = load_state(slice_dir)
    assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
    assert state["wrap_up"]["outcome"] is None, "not left out"
    assert not left_out_event(slice_dir)
    assert ("[wrap-up] stopped for the operator, not left out"
            in (slice_dir / "log.txt").read_text())
    return bail


def assert_stop_entered(slice_dir):
    """The resume entered that stop under the stage it was in."""
    assert "Run paused for an operator question in the wrap-up" \
        in entries_in_full(slice_dir)


def test_a_killed_wrap_up_sibling_gate_bails_and_the_resume_starts_it_over():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = LostWrapGateLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False])
        assert run_to_exit(r) == 4
        bail = assert_stopped_in_the_wrap_up(slice_dir)
        assert (f"lost mid-run, during `kc project test --project {PROJECT}` "
                f"in {sib} (output in "
                f"{slice_dir / 'wrap_up_gate_r1.log'})") in bail["details"]
        # one run, no second: the same tree meets the same limit; the
        # sibling's tree back on its base, nothing landed
        assert len(r.wrap_gate_calls) == 1 and r.doc_gate_calls == []
        calls = [(str(root), c) for root, c in r.fake_git.calls]
        gated = calls.index((str(sib), ("checkout", WRAP)))
        assert (str(sib), ("checkout", "main")) in calls[gated:]
        assert r.fake_git.refs[str(sib)]["main"] == "s0"
        assert r.fake_git.refs[str(repo)]["main"] == "m0"
        assert ("[wrap-up] modern-app tool container lost mid-run while `kc "
                f"project test --project {PROJECT}` ran in Sibling — the "
                "environment's, not the "
                "commits': the run stops for the operator") \
            in (slice_dir / "log.txt").read_text()

        r2 = resume_wrap_up(r, slice_dir, repo, sib)
        assert run_to_exit(r2) == 0
        assert len(r2.wrap_up_sessions) == 1
        assert "the stage starts again from a clean slate" \
            in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert_stop_entered(slice_dir)
        assert main_of(r2, sib) == [SW1, "s0"]
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_killed_wrap_up_doc_gate_bails_and_the_resume_starts_it_over():
    """The gate with its commits, and the run without them: a kill in either
    says nothing of whose red it is."""
    def red_then_lost(argv, log_file):
        tests.append(argv)
        if len(tests) == 3:
            log_file.write(LOST_LINE)
        return 1

    for doc_exec, ran in (
            (lost_on_test, ALL_DOC_GATE),
            # red twice on the branch, then lost on the base
            (lambda argv, log_file: 0 if argv[2] != "test"
             else red_then_lost(argv, log_file),
             [*ALL_DOC_GATE, APP_TEST, APP_TEST])):
        with tempfile.TemporaryDirectory() as tmp:
            tests = []
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            r = RealDocGateLoop(slice_dir, wrap_script(repo), repo_root=repo,
                                wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))],
                                doc_exec=doc_exec)
            assert run_to_exit(r) == 4
            assert_stopped_in_the_wrap_up(slice_dir)
            assert [cmd for cmd in r.doc_exec_calls
                    if cmd not in ALL_DOC_GATE[:2]] == ran[2:]
            # the tree back on the base, and nothing landed
            calls = [c for root, c in r.fake_git.calls
                     if str(root) == str(repo)]
            gated = calls.index(("checkout", WRAP))
            assert ("checkout", "main") in calls[gated:]
            assert main_of(r, repo) == ["m0"]

            r2 = resume_wrap_up(r, slice_dir, repo, loop=RealDocGateLoop)
            assert run_to_exit(r2) == 0
            assert len(r2.wrap_up_sessions) == 1
            # its own gate, then Delivery's
            assert r2.doc_exec_calls == ALL_DOC_GATE * 2
            # its count of gates goes on, so no earlier log is written over
            assert load_state(slice_dir)["wrap_up"]["gate_runs"] \
                == len(ran) // 2 + 1
            assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
            assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_killed_fixes_pass_gate_stops_the_pass_as_it_stops_a_run():
    """The memory is the operator's to give, and leaving the fixes out over it
    would have them made twice: the same command goes on from the gate."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before = sh(w.repo, "rev-parse", "main")

        class Loop(FixesLoop):
            _run_doc_gate = RunLoop._run_doc_gate

            def _doc_gate_exec(self, argv, log_file, *env):
                return lost_on_test(argv, log_file)

        r = Loop(w.slice_dir, [], repo_root=w.repo,
                 wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 4
        assert sh(w.repo, "rev-parse", "origin/main") == before
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "service_oom_killed" and bail["question"]
        document = Path(bail["document"]).read_text()
        assert "Give modern-app more memory" in document
        assert "The fixes pass of slice 074 stopped" in document
        state = load_state(w.slice_dir)
        assert state["fixes"]["entries"]["B1"]["state"] == "pending"
        assert state["run_phase"] == "done"
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r2) == 0
        assert not r2.wrap_up_sessions
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"


# -- the exit record, and the driver a run puts on record --------------------

def test_a_second_fresh_run_is_refused_before_the_start_and_off_the_record():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        before = (slice_dir / "state.json").read_text()
        again = ScriptedLoop(slice_dir, [], repo_root=repo)
        started = []
        again.on_start = lambda: started.append(True)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(again) == 2
        assert "Pass --resume" in err.getvalue()
        assert not started
        # the refusal is not this state's run: its exit record stands
        assert (slice_dir / "state.json").read_text() == before


def test_the_start_point_is_reached_once_before_the_first_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []

        def check(loop):
            seen.append("dispatched")

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], check),
                                     V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.on_start = lambda: seen.append("started")
        assert run_to_exit(r) == 0
        assert seen == ["started", "dispatched"]


def test_a_resume_clears_the_exit_record_before_anything_else():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert exit_record(slice_dir)["code"] == 3
        on_disk = []

        def look(loop):
            on_disk.append(load_state(slice_dir).get("exit"))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.on_start = lambda: look(r)
        r.script = [(*V["exec_done"], look), V["review_signoff"], *TAIL]
        assert run_to_exit(r) == 0
        assert on_disk == [None, None]
        assert exit_record(slice_dir)["code"] == 0
        assert "killed from outside" not in (slice_dir / "log.txt").read_text()


def test_a_resume_logs_a_driver_killed_from_outside():
    """A clean release truncates the holder note, so a note on a free lock
    with no exit record is a driver that died holding the lock."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert (slice_dir / "run.lock").read_text() == ""
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        (slice_dir / "run.lock").write_text(
            "host: pod\npid: 4242\nstarted: 2026-10-01T03:00:00+00:00\n")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert ("the previous driver (pid 4242, started "
                "2026-10-01T03:00:00+00:00) left no exit record: killed "
                "from outside") in log
        # the note is this driver's now, and released clean
        assert (slice_dir / "run.lock").read_text() == ""


def test_the_run_records_its_driver_and_a_resume_replaces_it():
    """state.json says where the run is: the driver run.lock's note names,
    on disk before the start is reported — and a resume's, once a resume
    holds the lock, wherever the run was before."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []
        first = ScriptedLoop(
            slice_dir, [("code-writer", {"outcome": "blocked",
                                         "summary": "x"})], repo_root=repo)
        first.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-a"), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(first) == 3
        driver = load_state(slice_dir)["driver"]
        assert seen == [driver]
        assert driver == {"environment": "env-a",
                          "host": loop_locks.socket.gethostname(),
                          "pid": os.getpid(), "started": driver["started"]}

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-b"):
            assert run_to_exit(r) == 0
        resumed = load_state(slice_dir)["driver"]
        assert resumed["environment"] == "env-b"
        assert resumed["started"] != driver["started"]
        assert seen[1] == resumed


def test_wait_answers_0_with_the_halt_and_where_it_stopped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = run_record(
            tmp, state={"run_phase": "phases", "exit": {"code": 7, "ts": "t"},
                        "halts": [{"at": "before P1", "run_phase": "phases",
                                   "ts": "t"},
                                  {"at": "before P3", "run_phase": "phases",
                                   "ts": "t"}]})
        code, out, _ = wait(slice_dir)
        assert code == 0
        assert out.splitlines() == ["ended: exit 7", "halted: before P3"]


def test_detach_with_a_dry_run_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = call(run_loop.cmd_run, slice_dir=tmp, resume=False,
                            verbose=False, dry_run=True, detach=True)
        assert code == 2 and "--detach" in err


# -- where each repo stood before the slice: a test-fixer's measure ----------
#
# Slice 039's product regression was ruled "a flake or a test race", and on
# that brief the test-fixer edited after 13 seconds. A fixer measures the red
# first, on the base branch as it stands and on the commit before the slice,
# which the driver names from its landings.

def test_the_slice_starts_are_each_repos_first_landing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        other = Path(tmp) / "Other"
        other.mkdir()
        link = Path(tmp) / "repo-link"
        link.symlink_to(repo)
        a, b, c, d = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {
            "1": {"status": "merged", **landed_in(repo, a, b)},
            "2": {"status": "merged", **landed_in(other, c, d)},
            # the same repo by another path, landed later: not its start
            "3": {"status": "merged", **landed_in(link, b, c)},
            "4": {"status": "merged"},
            "5": {"status": "pending", **landed_in(Path(tmp) / "Third", d, d)},
        }}
        assert r._slice_starts() == {str(repo): a, str(other): c}
        assert r._slice_start(link) == a
        assert r._slice_start(Path(tmp) / "Third") is None
        assert r._starts_line() == run_loop.STARTS_LINE.format(
            rows=f"  - {repo}: `{a}`\n  - {other}: `{c}`")
        r.state = {"phases": {"4": {"status": "merged"}}}
        assert r._slice_starts() == {} and r._starts_line() == ""


def test_the_test_and_doc_phases_name_where_each_repo_stood_before_the_slice():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        starts = run_loop.STARTS_LINE.format(
            rows=run_loop.STARTS_ROW.format(root=repo, sha="base123"))
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert f"- {line}\n{starts}" in test_prompt
        doc_prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {line}\n{starts}- Work on branch" in doc_prompt
    # no landing on record: no line, and nothing in its place
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo, {"1": {}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "Before this slice" not in prompt
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        assert f"- {line}\n- Work on branch" in prompt


# -- the spec repo's push (AIWF-159) -------------------------------------------
#
# Both loops push the spec repo after each commit of theirs and after each
# session they dispatched returns, and a push they could not make is the state
# file's `spec_unpushed`. The push itself is test_spec_repo_push.py's.

def test_the_run_loop_pushes_the_spec_repos_recorded_base_off_it_too():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        r.state = {"bases": {str(r.spec_root): "main"}}
        diverge(tmp, origin)
        spec_note(specs)
        hand_tip = on_a_hand_branch(specs)
        r._push_spec()   # refused on main: recorded
        assert r.state["spec_unpushed"]["error"].startswith(
            "git push refused: ")
        sh(specs, "checkout", "-q", "main")
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        base_tip = sh(specs, "rev-parse", "main")
        sh(specs, "checkout", "-q", "hand")
        r._push_spec()
        assert origin_main(origin) == base_tip
        assert not in_origin(origin, hand_tip)
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {base_tip[:12]} — spec_unpushed cleared")


def spec_slice(tmp, config=None):
    """make_slice's tree over real git: the specs a clone of a bare origin,
    everything committed and pushed; (slice_dir, repo, specs, origin)."""
    slice_dir, repo = make_slice(tmp, config=config)
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    _, origin = spec_with_origin(tmp, spec=specs)
    return slice_dir, repo, specs, origin


def spec_push_lines(slice_dir):
    return [line.split("] ", 1)[1] for line in
            (slice_dir / "log.txt").read_text().splitlines()
            if "[spec-push]" in line]


def test_the_run_loop_records_a_push_it_could_not_make_and_clears_it():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        # a push that lands with nothing recorded before it is no news
        tip = spec_note(specs)
        r._push_spec()
        assert origin_main(origin) == tip
        assert "spec_unpushed" not in r.state
        assert not (slice_dir / "log.txt").exists() \
            or not spec_push_lines(slice_dir)
        # refused: recorded, on disk, and logged once
        diverge(tmp, origin)
        tip = spec_note(specs, "second.md")
        r._push_spec()
        record = r.state["spec_unpushed"]
        assert set(record) == SPEC_KEYS and record["tip"] == tip
        assert load_state(slice_dir)["spec_unpushed"] == record
        refused = ("git push refused: ! [rejected] main -> main (fetch "
                   "first)")
        assert spec_push_lines(slice_dir) == [
            f"[spec-push] not pushed: {refused} — tip {tip[:12]}, 1 ahead, "
            "environment env-a"]
        # refused again for the same reason: the record moves on, its
        # `since` stands, and the log says nothing new
        since = record["since"]
        tip = spec_note(specs, "third.md")
        r._push_spec()
        record = load_state(slice_dir)["spec_unpushed"]
        assert (record["tip"], record["ahead"], record["since"]) == (
            tip, 2, since)
        assert len(spec_push_lines(slice_dir)) == 1
        # origin taken in by hand: the next push lands and clears it
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        head = sh(specs, "rev-parse", "HEAD")
        r._push_spec()
        assert origin_main(origin) == head
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {head[:12]} — spec_unpushed cleared")


def test_without_the_grant_or_with_push_off_the_run_loop_pushes_nothing():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id(None):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        before = origin_main(origin)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r.spec_push is False   # the default: no grant
        tip = spec_note(specs)
        r._push_spec()
        assert r.state["spec_unpushed"]["error"] == (
            "push not granted: the loop was launched without --spec-push")
        # push.enabled read afresh: switched off mid-run, it is the reason
        (repo / ".aiworkflowrc").write_text(rc(push=False))
        r.spec_push = True
        r._push_spec()
        disabled = (f"push is disabled: push.enabled = false in "
                    f"{repo}/.aiworkflowrc")
        assert r.state["spec_unpushed"]["error"] == disabled
        assert origin_main(origin) == before
        assert spec_push_lines(slice_dir) == [
            "[spec-push] not pushed: push not granted: the loop was launched "
            f"without --spec-push — tip {tip[:12]}, 1 ahead, environment "
            "(unset)",
            f"[spec-push] not pushed: {disabled} — tip {tip[:12]}, 1 ahead, "
            "environment (unset)"]
        # a dry run's loop pushes nothing at all
        r.dry_run = True

        def boom(*a, **kw):
            raise AssertionError("a dry run pushed")

        with patched(spec_repo_push, push_spec=boom):
            r._push_spec()


def spec_commit_messages(loop):
    return [c[c.index("-m") + 1] for c in loop.fake_git.specs_ops()
            if len(c) > 2 and c[2] == "commit"]


def test_the_run_loop_pushes_after_its_own_spec_commits():
    """After the report's creation, the stamp, and every report commit —
    each push sees the commit it follows as the spec repo's last."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.spec_push = True
        after = []
        r._push_spec = lambda: after.append(
            (spec_commit_messages(r) or [None])[-1])
        assert run_to_exit(r) == 0
        assert "slice 074: close-out report" in after
        assert "slice 074: stamp P1 done" in after
        assert set(spec_commit_messages(r)) <= set(after)
        # the grant is the launch's alone: never in state.json
        assert "spec_push" not in load_state(slice_dir)


def test_the_run_loop_pushes_after_every_session_and_one_that_bails():
    roles = ["code-writer", "code-reviewer", "doc-writer", "test-agent"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        events = []
        r._push_spec = lambda: events.append("push")
        ruled = r._rule_on_round

        def rule(role, *args, **kw):
            answer = ruled(role, *args, **kw)
            events.append(role)
            return answer

        r._rule_on_round = rule
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert [e for e in events if e != "push"] == roles
        # each round's ruling is followed at once by the push
        for i, event in enumerate(events):
            if event != "push":
                assert events[i + 1] == "push", events
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [("code-writer", TIMED_OUT)],
                         repo_root=repo)
        seen = []
        r._push_spec = lambda: seen.append(
            (len(r.sessions), len(r.state.get("bailouts") or [])))
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert load_state(slice_dir)["bailouts"][-1]["reason"] == "timeout"
        # pushed as the round bailed: its session ran, its stop not yet
        # recorded
        assert (1, 0) in seen, seen


def test_a_nudge_and_the_wrap_up_dispatch_push_the_spec_repo_after():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        order = []
        r._push_spec = lambda: order.append("push")

        def session(**kw):
            order.append("session")
            result = kc_session.SessionResult()
            result.result_text = "committed"
            return 0, result

        with patched(kc_session, run_kc_session=session):
            assert r._nudge("commit it", repo, "sess-1", "[t]",
                            "code-writer") is False
        assert order == ["session", "push"]
        order.clear()
        r._dispatch_wrap_up_session = lambda *a: order.append("wrap-up")
        r._dispatch_wrap_up("prompt", slice_dir / "wrap_up_result.json", {})
        assert order == ["wrap-up", "push"]


def test_the_spec_push_grant_rides_the_detached_driver():
    """`run --spec-push --detach`: the detached driver is a fork of the
    launching process, so the loop it runs is the one the flag built."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp)
        seen, parsed = [], []

        def detach(body, log_path):
            body(lambda: None)   # the grandchild's body, run here
            return 4242, 0, ""

        with patched(detached_run, detach=detach), \
                patched(RunLoop, run=lambda loop: seen.append(loop.spec_push)), \
                contextlib.redirect_stdout(io.StringIO()):
            for flag in (True, False):
                run_loop.cmd_run(type("Args", (), {
                    "slice_dir": str(slice_dir), "resume": flag,
                    "verbose": False, "dry_run": False, "detach": True,
                    "step": None, "spec_push": flag})())
        assert seen == [True, False]
        argv = ["run_loop.py", "run", str(slice_dir), "--resume", "--detach",
                "--spec-push"]
        with patched(run_loop, cmd_run=lambda args: parsed.append(args)), \
                patched(sys, argv=argv):
            run_loop.main()
        assert parsed[0].spec_push is True and parsed[0].detach is True


def test_the_spec_repo_s_diverged_base_is_left_for_the_run_to_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r._take_origin("1", r.spec_root, "main", "tip", "1",
                              "2") is None
        assert ("not moved: the run never rebases or merges the spec repo — "
                "it pushes it after each commit, and a push it could not "
                "make is state.json's spec_unpushed") in \
            (slice_dir / "log.txt").read_text()


# -- the fixes pass (AIWF-171) ---------------------------------------------------
#
# `run_loop.py fixes`, after the close-out is answered: the wrap-up's second
# dispatch over what the continuation marked `fix now`, on branches of its own,
# gated once over the stack, landed and pushed, and recorded by the driver —
# and the landing of a left-out wrap-up's branches (AIWF-176). Over real git
# with real origins, since what it records is a commit as the upstream holds
# it, which `rule --commit` checks for real; the session and the gates stay
# scripted.

def test_the_fixes_pass_with_nothing_ruled_fix_now_ends_at_once():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions and not r.delivery_gate_calls
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert (fx["stage"], fx["outcome"], fx["entries"]) == ("done", "nothing", {})
        assert state["exit"]["code"] == 0 and state["exit"]["pass"] == "fixes"
        assert state["driver"]["pass"] == "fixes"
        assert not sh(w.repo, "branch", "--list", FIXES)
        assert [s["code"] for s in state["progress"]] == ["wrap-up"]
        # the completed slice's lock goes with the pass
        assert not (w.slice_dir / "run.lock").exists()
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (
            0, ["ended: exit 0", "fixes: nothing was ruled fix now"])


def test_the_fixes_pass_is_refused_beside_a_live_pass_whose_lock_was_put_back():
    """The fixes pass refuses as the run does, before it reads or writes
    anything, and a completed slice's lock goes with the refusal as it goes
    with the pass."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        lock = w.slice_dir / "run.lock"
        with live_process(lock) as child:
            state = load_state(w.slice_dir)
            del state["exit"]
            state["driver"] = driver_record(child.pid, **{"pass": "fixes"})
            (w.slice_dir / "state.json").write_text(json.dumps(state))
            before = (w.slice_dir / "state.json").read_bytes()
            put_back = w.slice_dir / ".run.lock.tmp"
            put_back.write_text("")
            os.replace(put_back, lock)
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                assert fixes_to_exit(r) == 2
            text = err.getvalue()
            assert text.startswith(
                "Error: state.json records a driver that is still running "
                f"this slice, though {lock} is free:\n")
            assert f"pid {child.pid} on this host (" in text
            assert text.endswith(f"or stop it with `kill -INT {child.pid}`, "
                                 "before the fixes pass.\n")
            assert (w.slice_dir / "state.json").read_bytes() == before
            assert not r.wrap_up_sessions
            assert not sh(w.repo, "branch", "--list", FIXES)
            assert not lock.exists()


def test_the_fixes_pass_refuses_a_run_not_over_and_a_halt():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        state = load_state(w.slice_dir)
        state["run_phase"] = "docs"
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 2
        assert "fixes" not in load_state(w.slice_dir)
        assert load_state(w.slice_dir)["exit"] == state["exit"], "nothing recorded"
        state["run_phase"] = "done"
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        halt = Path(tmp) / "halt"
        halt.write_text("")
        with patched(loop_halts, HALT_FILE=halt):
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
            assert fixes_to_exit(r) == loop_halts.EXIT_HALTED
        assert "fixes" not in load_state(w.slice_dir)
        assert not r.wrap_up_sessions


def test_two_fixes_gated_green_are_landed_pushed_and_ruled_with_upstream_hashes():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong",
                      change="the page reads 'ready' — 'say ready', the operator")
            ruled_fix(w.slice_dir, "the chart pins the old tag", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.sib, "B2",
                                                          "chart.yaml")))])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        # the dispatch: the fixes pass's opening, what was ruled, the repos
        # with their branch and gate, and its own verdict file
        [session] = r.wrap_up_sessions
        assert session["agent"] == "wrap-up"
        prompt = session["prompt"]
        flat = " ".join(prompt.split())
        assert flat.startswith(
            "Slice 074_test_slice is built and its close-out answered. This is "
            "the fixes pass, the wrap-up's second dispatch")
        assert ("  2 entries are ruled fix now\n"
                "  B1 · fix now — the ruled change: the page reads 'ready' — "
                "'say ready', the operator\n") in prompt
        assert ("  B2 · fix now — as the proposal the ruling agreed to says: "
                "fix now: the chart pins the old tag\n") in prompt
        for root in (w.repo, w.sib):
            assert (f"  - {root} — branch {FIXES} — check: the targeted tests "
                    "of what you changed, in one process") in prompt
        assert "Strike nothing, and never push" in flat
        assert (f"Write your verdict to {w.slice_dir / 'fixes_result.json'}: "
                "`fixed`") in flat
        # asked for, or every fix in a tree that sessions share is a card
        assert ('`commits`, every commit you made, in any repo, oldest first, '
                'each as {"repo": "<its path>", "sha": "<its full sha>"}') in flat
        assert '"commits": [{"repo": ' in (
            kc_session.AGENTS_DIR / "wrap-up.md").read_text()
        assert "worklist <close-out.md> [--fixes]" in prompt
        # landed: each base fast-forwarded to its fix and pushed
        for root, eid in ((w.repo, "B1"), (w.sib, "B2")):
            assert sh(root, "log", "-1", "--format=%s", "main") \
                == f"{eid}: the ruled change"
            assert sh(root, "rev-parse", "main") == sh(root, "rev-parse",
                                                      "origin/main")
            assert not sh(root, "branch", "--list", FIXES)
            assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        b1_sha = sh(w.repo, "rev-parse", "main")
        b2_sha = sh(w.sib, "rev-parse", "main")
        # recorded by the driver: ruled done with the commit the upstream holds
        b1, b2 = entry_in(w.slice_dir, "B1"), entry_in(w.slice_dir, "B2")
        assert b1["strike"]["commit"] == b1_sha
        assert b2["strike"]["commit"] == b2_sha
        assert b1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{b1_sha[:12]}` in repo — the fixes "
            "pass's gate green over it (delivery_gate_r6.log), pushed, with no "
            "command that follows what it starts")
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert (fx["stage"], fx["outcome"], fx["reason"]) == ("done", "landed", None)
        assert fx["entries"]["B1"]["state"] == "landed"
        assert fx["entries"]["B1"]["commit"] == b1_sha
        assert fx["entries"]["B1"]["repo"] == str(w.repo)
        assert fx["repos"][str(w.repo)]["landed"] == b1_sha
        assert fx["repos"][str(w.sib)]["pushed"] is True
        assert fx["session"] == "sess-wrap-1"
        # gated before each push, and once more behind the last
        assert r.delivery_gate_calls == [("Sibling", True), ("repo", True)] * 3
        assert len(rows_of(w.slice_dir, "delivery-gate")) \
            == len(r.delivery_gate_calls), "one row a gate"
        [rnd] = state["delivery"]["rounds"]
        assert (rnd["pass"], rnd["outcome"]) == ("fixes", "delivered")
        # Pilot's tile: the close-out continuation's step, done, saying what
        # came of it, with its session and its time; the run's list is the
        # run's, as the run left it (D2)
        assert state["progress"] == [
            {"code": "wrap-up", "label": "Wrap-up", "state": "done"}]
        [fixes] = state["close_out_progress"]
        assert {k: fixes[k] for k in ("code", "label", "state", "kind",
                                      "conversations")} == {
            "code": "fixes", "label": "Fixes · 2 landed", "state": "done",
            "kind": "fixes", "conversations": ["sess-wrap-1"]}
        assert isinstance(fixes["duration"], int)
        assert state["exit"]["pass"] == "fixes"
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 0", f"landed: B1 {b1_sha}", f"landed: B2 {b2_sha}"])
        # the store's commits went out with --spec-push
        assert sh(w.specs, "rev-parse", "main") == sh(w.specs, "rev-parse",
                                                     "origin/main")
        assert "slice 074: close-out report after the fixes pass" in sh(
            w.specs, "log", "--format=%s", "main")


def test_a_fix_the_wrap_up_takes_back_is_carded_and_the_other_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   takes_back("B2")))])
        assert fixes_to_exit(r) == 0
        b1_sha = sh(w.repo, "rev-parse", "origin/main")
        assert sh(w.repo, "log", "-1", "--format=%s", b1_sha) \
            == "B1: the ruled change"
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == b1_sha
        # the one it took back: its card request stands, its ruling uncarried
        b2 = entry_in(w.slice_dir, "B2")
        assert b2["wrap_up"]["outcome"] == "card" and b2["wrap_up"]["by"] == "wrap-up"
        assert b2["restated"]["headline"] == "B2 needs a design"
        assert not b2["strike"] and not b2["ruling"].get("did")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "partial"
        assert fx["entries"]["B2"] == {
            "state": "carded", "landing": False, "commit": None, "repo": None,
            "card": "wrap-up", "written": True,
            "reason": "the wrap-up took the fix back: Tried the ruled change; "
                      "test_page went red on it."}
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == [
            "ended: exit 0", f"landed: B1 {b1_sha}",
            "carded: B2 — the wrap-up took the fix back: Tried the ruled "
            "change; test_page went red on it."]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            detached_run.cmd_status(types.SimpleNamespace(slice_dir=str(w.slice_dir)))
        out = printed.getvalue()
        assert "  fixes pass: stage done, partial" in out.splitlines()
        assert f"    landed: B1 {b1_sha}" in out.splitlines()


def test_a_gate_red_twice_lands_nothing_and_every_entry_gets_the_drivers_card():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [("test-fixer", {
                          "outcome": "issues", "summary": "the page is wrong"})],
                      repo_root=w.repo, delivery_gates=[False, False],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.repo, "B2", "b.txt")))])
        assert fixes_to_exit(r) == 0
        assert r.delivery_gate_calls == [("repo", False)] * 2
        # nothing landed, nothing pushed; the branch stays, unmerged
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "--format=%s", f"main..{FIXES}").splitlines() \
            == ["B2: the ruled change", "B1: the ruled change"]
        assert sh(w.repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        reason = ("the fixes were made, and `kc project test --project app` in "
                  "repo is red with them on two runs (delivery_gate_r2.log) and "
                  "green without them (delivery_gate_r2_without.log). The "
                  "test-fixer's round (r1) answered `issues`: the page is wrong")
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("carded", reason)
        for eid, headline in (("B1", "the page reads wrong"),
                              ("B2", "the status line is stale")):
            assert fx["entries"][eid]["state"] == "carded"
            assert fx["entries"][eid]["card"] == "driver"
            entry = entry_in(w.slice_dir, eid)
            assert not entry["strike"] and not entry["ruling"].get("did")
            assert entry["wrap_up"]["outcome"] == "card"
            assert entry["proposal"] == close_out_fixes.FIXES_CARD_PROPOSAL
            assert entry["restated"]["by"] == "the run loop"
            assert entry["restated"]["headline"] == headline
            sha = sh(w.repo, "rev-parse", f"{FIXES}~1" if eid == "B1" else FIXES)
            assert entry["restated"]["body"] == [
                "The fix this entry was ruled for did not land in the fixes "
                f"pass: {reason}. `{sha[:12]}` is on the branch `{FIXES}` in "
                "repo.", "", f"The body of {headline}."]
            card = close_out_document.card_view(w.slice_dir, [eid])
            assert card.startswith(f"{headline}\n\nThe fix this entry was ruled")
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines()[1] == \
            f"carded: B1 — {loop_basics._clip(fx['entries']['B1']['reason'], 240)}"


def test_a_soft_failure_of_the_fixes_pass_lands_nothing():
    if shutil.which("git") is None:
        return
    # the session timed out after it committed
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(TIMED_OUT, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "-1", "--format=%s", FIXES) == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        why = f"the session timed out after {driver_config.TIMEOUTS['wrap-up']}s"
        assert fx["reason"] == why
        assert fx["entries"]["B1"]["reason"] == (
            f"{why}. `{sh(w.repo, 'rev-parse', FIXES)[:12]}` is on the branch "
            f"`{FIXES}` in repo")
        assert entry_in(w.slice_dir, "B1")["wrap_up"]["outcome"] == "card"
    # uncommitted work in a repo it would branch: no dispatch at all
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        (w.repo / "a.txt").write_text("someone's edit\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions
        assert (w.repo / "a.txt").read_text() == "someone's edit\n", "left as found"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["reason"] == "uncommitted changes in repo before its dispatch"
        assert fx["entries"]["B1"]["state"] == "carded"


def test_the_fixes_pass_leaves_a_shared_repo_to_its_sessions():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])

        def another(loop):
            commit_file(w.sib, "other.yaml", "o\n", "another session's")
            (w.sib / "chart.yaml").write_text("another session's, uncommitted\n")

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   another))])
        assert fixes_to_exit(r) == 0
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("landed", None)
        assert list(fx["repos"]) == [str(w.repo)]
        assert real_log(w.sib)[0] == "another session's"
        assert (w.sib / "chart.yaml").read_text() \
            == "another session's, uncommitted\n"


def test_what_was_written_over_a_fixes_passs_stop_stays_when_it_starts_over():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (FIXES_DONE, doing(takes_back("B1"), interrupted))])
        assert fixes_to_exit(r) == 130
        assert entry_in(w.slice_dir, "B1")["wrap_up"]["outcome"] == "card"
        close_out_store.append_entry(w.slice_dir, "defect", "entered by hand", "b",
                                     consequence="c", labels=FIX_LABELS)
        found = []
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                       wrap_ups=[(FIXES_DONE, doing(
                           lambda loop: found.append(
                               entry_in(w.slice_dir, "B1")),
                           fix_in(w.repo, "B1")))])
        assert fixes_to_exit(r2) == 0
        [b1] = found
        assert not b1.get("restated") and not b1["wrap_up"] and b1["fix_now"]
        assert b1["proposal"] == "fix now: a page"
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"
        assert entry_in(w.slice_dir, "B2")["headline"] == "entered by hand"


def test_what_an_interrupted_fixes_session_entered_as_owed_stays():
    """What it committed where sessions share a tree stands, so what it found
    there that no push may carry has to hold the next one all the same."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            for due in ("push", None):
                close_out_store.append_entry(
                    w.slice_dir, "defect", f"found, due {due}", "b", due=due,
                    by="wrap-up", consequence="c", labels=FIX_LABELS)
            raise KeyboardInterrupt

        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(FixesLoop(
                w.slice_dir, [], repo_root=w.repo,
                wrap_ups=[(FIXES_DONE, interrupted)])) == 130
            assert fixes_to_exit(FixesLoop(
                w.slice_dir, [], repo_root=w.repo,
                wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])) == 4
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "owed_hold"
        assert [e["headline"] for e in json.loads(
            (w.slice_dir / "close-out.json").read_text())["entries"]] == [
            "a page", "found, due push"]


def test_a_fixes_pass_that_starts_over_takes_no_criterion_back():
    """Its session rewords none, so one worded otherwise is the operator's."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: (
            ruled_fix(w.slice_dir, "a page"),
            write_criteria(w.slice_dir, {"description": "The page says 5."})))

        def interrupted(loop):
            raise KeyboardInterrupt

        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo,
            wrap_ups=[(FIXES_DONE, doing(interrupted))])) == 130
        words(w.slice_dir, "V01", "The operator's words.")
        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
            wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])) == 0
        assert wording(w.slice_dir) == {"V01": "The operator's words."}


def test_a_fixes_pass_is_not_taken_up_over_a_store_that_does_not_read():
    """What was written over the stop would go with its session's writes."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            raise KeyboardInterrupt

        assert fixes_to_exit(FixesLoop(
            w.slice_dir, [], repo_root=w.repo,
            wrap_ups=[(FIXES_DONE, doing(interrupted))])) == 130
        path = w.slice_dir / "close-out.json"
        path.write_text(path.read_text() + ",")
        broken = path.read_text()
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 3
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert f"{path} is not valid JSON: " in bail["details"]
        assert path.read_text() == broken


def test_a_red_the_base_has_too_does_not_leave_the_fixes_out():
    """The suite is as red on the commit the fixes stand on."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      doc_gates=[False, False], delivery_gates=[False, False],
                      base_gates=[False],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        # an entry of its own asks for a card, and the operator hears of it
        [red] = [e for e in json.loads((w.slice_dir / "close-out.json").read_text())["entries"]
                 if "red without the fixes" in e["headline"]]
        assert red["proposal"].startswith("card: ")
        assert f"asks: {red['id']} — {red['headline']}" \
            in wait(w.slice_dir)[1].splitlines()


def test_a_fix_in_a_shared_repo_goes_out_with_the_others():
    """It is committed on the branch checked out there, as every session
    commits there, and the operator had read that it was not made."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            ruled_fix(w.slice_dir, "the chart", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        made = []
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (reports(made), doing(fix_in(w.repo, "B1"), lambda loop: made.append(
                (w.sib, commit_file(w.sib, "chart.yaml", "the new tag\n",
                                    "B2: the ruled change")))))])
        assert fixes_to_exit(r) == 0
        b2 = load_state(w.slice_dir)["fixes"]["entries"]["B2"]
        sha = sh(w.sib, "rev-parse", "origin/main")
        assert (b2["state"], b2["commit"], b2["repo"]) == (
            "landed", sha, str(w.sib)), b2["reason"]
        assert ("Sibling", True) in r.delivery_gate_calls
        assert f"  - {w.sib} — main, the branch that is checked out there" \
            in r.wrap_up_sessions[0]["prompt"]


def test_a_shared_repos_fix_that_is_left_out_is_said_to_stand_there():
    """Nothing takes a commit back where other sessions stand on it."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the chart", repo="Sibling"))
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        for timed_out in (True, False):
            made = []
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                          delivery_gates=[False, False], wrap_ups=[
                (TIMED_OUT if timed_out else reports(made),
                 lambda loop, made=made: made.append((w.sib, commit_file(
                    w.sib, "chart.yaml", f"{loop}\n",
                    "B1: the ruled change"))))])
            assert fixes_to_exit(r) == 0
            sha = sh(w.sib, "rev-parse", "main")
            [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
            assert b1["state"] == "carded"
            assert (f"`{sha[:12]}` in Sibling, which sessions share, has this "
                    "entry's id in the subject and stays there" if timed_out else
                    f"`{sha[:12]}` stays on main in Sibling, where other work "
                    "stands on it, and goes out with the next push there") \
                in b1["reason"]
            # it is a card by now: another pass makes it on a new mark alone
            close_out_fixes.fix_now_entry(w.slice_dir, "B1", "run-slice",
                                          change="once more")


def test_the_fixes_session_is_told_what_never_to_print():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            plan = w.slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace(
                f"Target: {PROJECT}\n",
                f"Target: {PROJECT}\nNever print: keys/x.pem\n", 1))

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "redact_secrets.py --root <repo> <range>" in prompt
        assert "`keys/x.pem`" in prompt and ":(exclude)keys/x.pem" in prompt


def test_a_fix_committed_in_the_spec_repo_before_a_stop_is_recorded_as_made():
    """Nothing takes it back there, so the session of the pass that starts over
    is told of it by name. Where that one reports it as its entry's fix it is,
    and where it does not, it may be another slice's: each has a B1."""
    if shutil.which("git") is None:
        return
    for theirs in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            fix_before_a_stop(tmp, theirs)


def fix_before_a_stop(tmp, theirs):
    w = fixes_world(tmp, plant=lambda w: ruled_fix(
        w.slice_dir, "the design record", repo="specs"))

    def interrupted(loop):
        commit_file(w.specs, "design.md", "it syncs on start\n",
                    "B1: the design record syncs on start")
        raise KeyboardInterrupt

    r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                  wrap_ups=[(FIXES_DONE, interrupted)])
    with contextlib.redirect_stderr(io.StringIO()):
        assert fixes_to_exit(r) == 130
    sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
    r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
        (reports([] if theirs else [(w.specs, sha)]),)])
    assert fixes_to_exit(r2) == 0
    b1 = load_state(w.slice_dir)["fixes"]["entries"]["B1"]
    assert (b1["state"], b1["commit"]) == (
        ("carded", None) if theirs else ("landed", sha)), b1["reason"]
    prompt = r2.wrap_up_sessions[0]["prompt"]
    assert f"  - `{sha[:12]}` in {w.specs}: B1: the design record" in prompt
    assert "or a session of another slice" in flat(prompt)


def test_what_a_person_did_on_a_fixes_branch_over_a_stop_is_kept():
    """The pass starts over and cuts its branch anew: the session's commit
    goes, and a hotfix and an edit made there meanwhile do not."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))

        def interrupted(loop):
            fix_in(w.repo, "B1")(loop)
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, interrupted)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 130
        assert sh(w.repo, "rev-parse", "--abbrev-ref", "HEAD") == FIXES
        hotfix = commit_file(w.repo, "b.txt", "b, by hand\n", "a hotfix")
        (w.repo / "a.txt").write_text("an edit by hand\n")
        r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                       wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r2) == 0
        assert sh(w.repo, "log", "--format=%s", "origin/main").splitlines() \
            == ["B1: the ruled change", "init"]
        assert sh(w.repo, "rev-parse", "aside/074-fixes") == hotfix
        [patch] = (w.slice_dir / "set-aside").glob("*.patch")
        assert "+an edit by hand" in patch.read_text()
        # the document is answered, so the pass's own lines bring it up
        [event] = [e for e in json.loads((w.slice_dir / "close-out.json").read_text())["entries"]
                   if e["kind"] == "event"]
        assert "`aside/074-fixes`" in "\n".join(event["body"])
        assert f"asks: {event['id']} — {event['headline']}" \
            in wait(w.slice_dir)[1].splitlines()


def test_a_noted_red_is_read_where_the_closed_slices_folder_is_now():
    """The run kept its logs' paths, and closing the slice moved the folder: a
    log that is not found says nothing, and any red would pass for the noted
    one."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        log = w.slice_dir / "sweeps" / "r1" / "repo_app_test.log"
        log.parent.mkdir(parents=True)
        log.write_text("1 failed\n")
        failed_tests.failed_tests_path(log, PROJECT).write_text("test_old\n")
        was = w.specs / "slices" / w.slice_dir.name     # before it was closed
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        r.state = {"noted_reds": [{
            "repo": str(w.repo), "component": PROJECT, "sweep": 1,
            "logs": [str(was / log.relative_to(w.slice_dir))]}]}
        assert r._noted_red(w.repo, PROJECT)[0] == ["test_old"]


def test_a_commit_the_fixes_session_makes_outside_its_branch_is_kept():
    """Its base goes back to where it stood, and nothing of the pass lands."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before, made = sh(w.repo, "rev-parse", "main"), []

        def astray(loop):
            sh(w.repo, "checkout", "-q", "main")
            made.append(commit_file(w.repo, "b.txt", "astray\n", "astray"))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, astray)])
        assert fixes_to_exit(r) == 0
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "aside/074-fixes") == made[0]
        [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
        assert "kept on `aside/074-fixes`" in b1["reason"]


def test_a_repo_the_plan_holds_gets_no_fixes_branch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True,
                        holds="\n## Push holds\n\n- ../Sibling — the operator "
                              "pushes the chart\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "- The plan holds these repos (`## Push holds`)" in prompt
        assert "  - ../Sibling — the operator pushes the chart" in prompt
        assert f"  - {w.sib} — branch" not in prompt
        fx = load_state(w.slice_dir)["fixes"]
        assert list(fx["repos"]) == [str(w.repo)]
        assert not sh(w.sib, "branch", "--list", FIXES)
        assert {repo for repo, _ in r.delivery_gate_calls} == {"repo"}
        assert fx["entries"]["B1"]["state"] == "landed"


def test_a_left_out_wrap_ups_branches_land_and_what_it_wrote_comes_back():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        assert close_out_routes.route(entry_in(w.slice_dir, w.event))[0] \
            == "operator:landing"
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True])
        assert fixes_to_exit(r) == 0
        # the landing is the driver's: no session
        assert not r.wrap_up_sessions
        assert set(r.delivery_gate_calls) == {("repo", True)}
        # the wrap-up's two commits picked onto the base, gated, pushed
        assert sh(w.repo, "log", "--format=%s", "origin/main").splitlines()[:3] \
            == ["B2: the status", "B1: the page", "docs: the doc phase"]
        p2 = sh(w.repo, "rev-parse", "origin/main")
        p1 = sh(w.repo, "rev-parse", "origin/main~1")
        assert {p1, p2}.isdisjoint({w.w1, w.w2})
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert fx["entries"][w.event]["state"] == "landed"
        assert fx["entries"][w.event]["commit"] == p2
        # the event ruled done, naming what landed, on the upstream's hash
        event = entry_in(w.slice_dir, w.event)
        assert event["strike"]["commit"] == p2
        assert event["ruling"]["did"].startswith(
            f"landed the wrap-up's branches in the fixes pass: 2 commit(s) in "
            f"repo, `{p2[:12]}` the last — the fixes pass's gate green over it "
            "(delivery_gate_r2.log), pushed, with no command that follows what "
            "it starts; what the wrap-up wrote to the store is back on B1, B2 "
            "and T1")
        # B1, unruled: its strike back, remapped to the commit that landed
        b1 = entry_in(w.slice_dir, "B1")
        assert b1["strike"]["commit"] == p1 and b1["strike"]["by"] == "wrap-up"
        assert b1["notes"][-1]["history"] == close_out_entry.LANDED
        # B2, ruled since: the ruling stands — no strike over it, a note
        b2 = entry_in(w.slice_dir, "B2")
        assert not b2["strike"] and b2["ruling"]["answer_lines"]["answer"] == "card"
        assert f"It had struck the entry — fixed (`{p2}`) — and the ruling " \
               "stands" in " ".join(b2["notes"][-1]["text"])
        # T1, ruled since: its restatement back, so the card filed from it is
        # the wrap-up's text; its mark is not
        t1 = entry_in(w.slice_dir, "T1")
        assert t1["restated"]["headline"] == "pin the page"
        assert not t1.get("wrap_up")
        card = close_out_document.card_view(w.slice_dir, ["T1"])
        assert card.startswith("pin the page\n\nA test that reads the page's status.")
        # no section opens with "not landed" any more
        assert close_out_document._ask_lead(t1, "Comes to you", "operator:x", "") is None
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"landed: {w.event} {p2}"]


def test_a_left_out_wrap_ups_picks_are_recorded_as_a_moved_origin_left_them():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        far = Path(tmp) / "far"
        sh(tmp, "clone", "-q", sh(w.repo, "remote", "get-url", "origin"),
           str(far))

        class Loop(FixesLoop):
            def _run_doc_gate(self, ds, *args, **kw):
                if not self.delivery_gate_calls:
                    pushed(far, "theirs.txt", "x\n")
                return super()._run_doc_gate(ds, *args, **kw)

        r = Loop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        p1, p2 = sh(w.repo, "rev-list", "--reverse", "-2",
                    "origin/main").split()
        assert "theirs.txt" in sh(w.repo, "ls-tree", "--name-only", p1)
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert entry_in(w.slice_dir, w.event)["strike"]["commit"] == p2
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == p1


def test_a_landing_stopped_before_its_record_brings_nothing_back_twice():
    """The store has what the wrap-up wrote by then, an entry of its own among
    it, and the event is not ruled."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)

        def stops(*_, **__):
            raise KeyboardInterrupt
        with patched(run_loop, fixes_landed=stops):
            assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
        once = entry_in(w.slice_dir, "B1")
        assert once["strike"]
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
        assert entry_in(w.slice_dir, "B1") == once
        assert "is back on B1, B2 and T1" in \
            entry_in(w.slice_dir, w.event)["ruling"]["did"]


def dropped_over_a_stop(w, keep):
    """The pass of `left_out_world` stopped as its delivery begins, the picks
    but for those of `keep` taken off its branch by hand, and taken up."""
    def stops(*_):
        raise KeyboardInterrupt
    with patched(run_loop.fixes_delivery, _round=stops):
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
    picks = [new for _, new in load_state(w.slice_dir)["fixes"]["picked"][
        w.event][str(w.repo)]]
    sh(w.repo, "checkout", "-q", FIXES)
    sh(w.repo, "reset", "-q", "--hard", "HEAD~2")
    for sha in picks:
        if sha in [picks[n] for n in keep]:
            sh(w.repo, "cherry-pick", sha)
    sh(w.repo, "checkout", "-q", "main")
    assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
    return picks, load_state(w.slice_dir)["fixes"]["entries"][w.event]


def test_a_landing_whose_commit_was_taken_out_by_hand_says_so():
    """And no strike by that commit comes back: its entry is not fixed."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[1])
        assert sh(w.repo, "log", "--format=%s", "-2", "origin/main"
                  ).splitlines() == ["B2: the status", "docs: the doc phase"]
        assert ent["state"] == "landed"
        did = entry_in(w.slice_dir, w.event)["ruling"]["did"]
        assert "1 commit(s) in repo" in did
        assert "1 more taken out by hand while the pass stood stopped: " \
            f"`{w.w1[:12]}`" in did
        b1 = entry_in(w.slice_dir, "B1")
        assert not b1["strike"]
        assert "that commit was taken out by hand, so the entry stands" in \
            " ".join(b1["notes"][-1]["text"])
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[])
        assert ent["state"] == "carded"
        assert "were taken out by hand in repo" in ent["reason"]
        assert not entry_in(w.slice_dir, "B1")["strike"]


def test_a_left_out_landing_that_does_not_pick_cleanly_is_carded():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp, conflict=True)
        origin = sh(w.repo, "rev-parse", "origin/main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls and not r.wrap_up_sessions
        assert sh(w.repo, "rev-parse", "origin/main") == origin
        assert sh(w.repo, "status", "--porcelain") == ""
        assert not sh(w.repo, "branch", "--list", FIXES), "an empty branch goes"
        reason = (f"the wrap-up's commit {w.w1[:12]} does not cherry-pick cleanly "
                  f"onto {FIXES} in repo (conflicts in a.txt)")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["entries"][w.event]["reason"] == reason
        event = entry_in(w.slice_dir, w.event)
        assert event["wrap_up"]["outcome"] == "card"
        assert not event["ruling"].get("did")
        # nothing the wrap-up wrote came back
        assert not entry_in(w.slice_dir, "B1")["strike"]
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"carded: {w.event} — {reason}"]


def test_a_fix_in_the_spec_repo_lands_with_its_commit_on_the_upstream():
    """An edit a project rule reserves for the operator's word, agreed to:
    the pass makes it in the spec repo, on the branch checked out there, and
    the commit as origin holds it is the record — no code repo is gated."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            eid = close_out_store.append_entry(
                w.slice_dir, "prose", "the design record says on demand", "b",
                consequence="a reader is misled", labels={**FIX_LABELS,
                                                          "repo": "specs"})
            close_out_wrap_up.restate_entry(w.slice_dir, eid, "wrap-up",
                                            "say it syncs on start",
                                            "design.md: on demand → on start; the rule")
            close_out_wrap_up.propose_entry(w.slice_dir, eid, "wrap-up",
                                            "Edit design.md on your word.", mark="word")
            testkit_fixes.ruled(w.slice_dir, eid)
            close_out_fixes.fix_now_entry(w.slice_dir, eid, "run-slice")

        w = fixes_world(tmp, plant=plant)

        made = []

        def edit(loop):
            made.append((loop.spec_root, commit_file(
                loop.spec_root, "design.md", "it syncs on start\n",
                "P1: the design record syncs on start")))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(reports(made), edit)])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
        assert sh(w.specs, "merge-base", "--is-ancestor", sha, "origin/main") == ""
        p1 = entry_in(w.slice_dir, "P1")
        assert p1["strike"]["commit"] == sha
        assert p1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{sha[:12]}` in specs — no gate of the "
            "fixes pass covers the spec repo")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["spec_commits"] == [[sha, "P1: the design record syncs on start"]]
        assert fx["entries"]["P1"]["repo"] == str(w.specs)
        assert not sh(w.repo, "branch", "--list", FIXES)


# -- the fixes pass's setup (AIWF-278) -----------------------------------------
#
# The pass runs after the run's end, which removes a scratch clone once nothing
# in it is the run's alone. Before anything else it sets up each repo it works
# in, as a run's start does, cloning such a clone again; a repo it cannot set
# up is a bail, `fixes_setup`, with nothing carded and every mark left on.

def recloning(w, fails=None):
    """(the `ensure_clone` calls as (target, owned), the patch) — the
    world's scratch root, and `ensure_clone` faked to clone the Widget's
    origin again at its clone path, or to raise `fails`."""
    calls = []

    def ensure(target, *, owned=False):
        calls.append((target, owned))
        if fails is not None:
            raise fails
        path = run_loop.github_target.clone_path(target)
        sh(w.scratch, "clone", "-q", str(w.scratch / "origins" / "Widget.git"),
           str(path))
        return path

    return calls, patched(run_loop.github_target, SCRATCH_ROOT=w.scratch,
                          ensure_clone=ensure)


def test_the_fixes_pass_sets_up_each_repo_it_works_in_before_its_dispatch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the page reads wrong"))
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)

        # a red setup stays the warning it is at a run's start
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      setup_rcs=[1], wrap_ups=[(FIXES_DONE, works)])
        assert fixes_to_exit(r) == 0
        assert seen == [[w.sib, w.repo]]
        # and once more where the fix is, before the gate
        assert [(argv, cwd) for argv, cwd, _ in r.setup_runs] == [
            (SETUP_ARGV, root) for root in (w.sib, w.repo, w.repo)]
        log = (w.slice_dir / "log.txt").read_text()
        assert f"warning: [setup] {w.sib.name} → RED (exit 1" in log
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"


def test_a_scratch_clone_the_runs_end_removed_is_cloned_again_and_its_fix_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, clone=True)
        assert not w.widget.exists()
        calls, patch = recloning(w)
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)
            fix_in(w.widget, "B2", "widget.yaml")(loop)

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True], wrap_ups=[(FIXES_DONE, works)])
        with patch:
            assert fixes_to_exit(r) == 0
        # cloned again, unowned, on the base the run recorded, and set up
        assert calls == [(GITHUB, False)]
        assert seen == [[w.repo, w.widget]]
        log = (w.slice_dir / "log.txt").read_text()
        assert (f"[fixes] Widget cloned again at {w.widget}, on develop — the "
                "run's end removed it") in log
        assert f"  - {w.widget} — branch {FIXES}" in r.wrap_up_sessions[0]["prompt"]
        # both fixes landed and pushed, the one in the present repo too
        assert sh(w.widget, "log", "-1", "--format=%s", "develop") \
            == "B2: the ruled change"
        assert sh(w.widget, "rev-parse", "develop") == sh(
            w.widget, "rev-parse", "origin/develop")
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "landed"
        assert fx["entries"]["B2"]["repo"] == str(w.widget)
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def test_a_repo_the_fixes_pass_cannot_set_up_bails_with_every_fix_now_mark_on():
    """The incident: a gone repo was a soft failure, so the pass landed
    nothing and carded every entry, one in a present repo too. Now every
    repo's failure is one bail, before the store is committed or anything
    dispatched: the marks stay on, the entries pending, and the same command
    lands the fixes once the repos are back."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, sibling=True, clone=True)
        away = w.sib.with_name("Sibling.away")
        w.sib.rename(away)          # gone, and no scratch clone of the plan's
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        store = (w.slice_dir / "close-out.json").read_text()
        calls, patch = recloning(w, fails=ValueError(
            "`git clone https://github.com/acme/Widget` failed (rc=128).\n"
            "fatal: could not read Username"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        err = io.StringIO()
        with patch, contextlib.redirect_stderr(err):
            assert fixes_to_exit(r) == 3
        assert calls == [(GITHUB, False)]
        assert not r.wrap_up_sessions and not r.setup_runs
        assert "BAIL-OUT (fixes_setup)" in err.getvalue()
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert {k: v for k, v in bail.items() if k not in ("details", "ts")} == {
            "reason": "fixes_setup", "phase": None, "question": False,
            "document": None, "attach": []}
        assert bail["details"].splitlines() == [
            f"{w.sib} is gone, and it is no scratch clone the pass clones "
            "again — restore it, then run the pass again",
            f"{w.widget} is gone, and cloning `{GITHUB}` there again failed: "
            "`git clone https://github.com/acme/Widget` failed (rc=128). "
            "fatal: could not read Username — clone it there, then run the "
            "pass again"]
        # nothing carded, the store untouched, every mark on
        assert (w.slice_dir / "close-out.json").read_text() == store
        assert [e["id"] for e, _ in close_out_fixes.fixes_worklist(w.slice_dir)] \
            == ["B1", "B2"]
        for eid in ("B1", "B2"):
            entry = entry_in(w.slice_dir, eid)
            assert entry["fix_now"] and not entry.get("restated")
            assert (entry.get("wrap_up") or {}).get("outcome") != "card"
            assert entry["proposal"] != close_out_fixes.FIXES_CARD_PROPOSAL
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert [e["state"] for e in fx["entries"].values()] == ["pending"] * 2
        assert (fx["store"], fx["repos"]) == (None, {})
        assert (state["exit"]["code"], state["exit"]["pass"]) == (3, "fixes")
        assert not state["bailouts"], "the run's own, untouched"
        # the step banked, its clock stopped, as an interrupt or a halt leaves
        # it, and the close-out's clock running again
        close, fixes = state["close_out_progress"]
        assert (fixes["code"], fixes["state"]) == ("fixes", "active")
        assert "started" not in fixes and "paused" not in close
        where = os.path.abspath(w.slice_dir)
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 3", "reason: fixes_setup",
            f"bailout: {os.path.join(where, 'bailout.json')}",
            f"next: python3 {run_loop.SCRIPT} fixes {where} --detach"])
        # the repos back, the same command: both fixes land, one step
        away.rename(w.sib)
        calls, patch = recloning(w)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(
                          fix_in(w.repo, "B1"),
                          fix_in(w.widget, "B2", "widget.yaml")))])
        with patch:
            assert fixes_to_exit(r) == 0
        assert calls == [(GITHUB, False)]
        assert not (w.slice_dir / "bailout.json").exists()
        state = load_state(w.slice_dir)
        assert [e["state"] for e in state["fixes"]["entries"].values()] \
            == ["landed"] * 2
        assert [(s["code"], s["state"]) for s in state["close_out_progress"]] \
            == [("close-out", "active"), ("fixes", "done")]
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def test_a_stale_bailout_json_is_gone_once_a_fixes_pass_starts():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        stale = w.slice_dir / "bailout.json"
        stale.write_text(json.dumps({"reason": "fixes_setup", "phase": None,
                                     "details": "an earlier pass's"}))
        # a refusal at the start leaves it: the pass did not start
        state = load_state(w.slice_dir)
        (w.slice_dir / "state.json").write_text(
            json.dumps(dict(state, run_phase="docs")))
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 2
        assert stale.exists()
        (w.slice_dir / "state.json").write_text(json.dumps(state))
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
        assert not stale.exists()
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0",
                                    "fixes: nothing was ruled fix now"]


# -- the close-out continuation's steps (D2, AIWF-200) --------------------------
#
# The continuation is a work item of its own, and its list is the close-out's
# steps alone, state.json's `close_out_progress`: `close-out`, which its
# session publishes through `progress --close-out`, and `fixes` where a fixes
# pass runs, which its launcher lists pending and its `wait` carries on, the
# close-out's clock standing paused while it runs.

def test_a_fixes_pass_that_never_runs_finishes_its_listed_step_unrun():
    """AIWF-200: the `fixes` step the launcher listed pending is on record
    from the pass's start; a pass that finds nothing marked, or is refused
    past its start, finishes it unrun, with no duration, so the
    continuation's list is whole; the close-out's clock runs on, and
    `--close-out done` sees both steps done."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = fixes_world(tmp, plant=lambda w: close_out_store.append_entry(
            w.slice_dir, "event", "resumed", "b", consequence="none"))
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=40)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions
        close, fixes = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["code"], fixes["state"]) == ("fixes", "done")
        assert "duration" not in fixes
        assert (close["state"], close.get("paused")) == ("active", None)
        with pilot() as fake:
            assert wait(w.slice_dir)[0] == 0
        assert fake.sent[-1] == [sent_step("close-out", "active"),
                                 sent_step("fixes", "done")]
        clock[0] += timedelta(seconds=20)
        with pilot() as fake:
            close_out_step(w.slice_dir, "done")
        assert fake.sent == [[sent_step("close-out", "done", 60),
                              sent_step("fixes", "done")]]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        # refused past its start: the projects could not be listed
        w = pass_world(tmp)

        def refused(cwd):
            raise run_loop.Bailout("kc", details="kc project list failed")

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        with patched(kc_environment, load_project_dirs=refused), \
                contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 3
        [fixes] = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["state"], "duration" in fixes) == ("done", False)


def pass_world(tmp):
    return fixes_world(tmp, plant=lambda w: ruled_fix(
        w.slice_dir, "the page reads wrong"))


def test_the_fixes_pass_publishes_the_continuations_list_and_its_own_time():
    """D2: the pass's steps are the continuation's — `wait` publishes the
    close-out and `fixes`, never the run's — `fixes` active with its session
    while it runs and done with its seconds, the close-out's clock paused
    meanwhile, so `--close-out done` gives the close-out its own work alone,
    and the fixes pass's debrief entry stands under `fixes`."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = pass_world(tmp)
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=60)           # the absorb
        during = []

        def works(loop):
            during.append(load_state(loop.slice_dir)["close_out_progress"])
            clock[0] += timedelta(seconds=300)
            fix_in(w.repo, "B1")(loop)

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, works)])
        assert fixes_to_exit(r) == 0
        [(close, fixes)] = during
        assert (close["state"], close["paused"], close["spent"]) == (
            "active", "fixes", 60)
        assert (fixes["state"], fixes["conversations"]) == (
            "active", ["sess-wrap-1"])
        with pilot() as fake:
            code, _, _ = wait(w.slice_dir)
        assert code == 0
        assert fake.sent[-1] == [
            sent_step("close-out", "active"),
            sent_step("fixes", "done", 300, ["sess-wrap-1"],
                      label="Fixes · 1 landed")]
        clock[0] += timedelta(seconds=120)          # the rest of the rulings
        with pilot() as fake:
            assert close_out_step(w.slice_dir, "done") == (0, "", "")
        assert fake.sent == [[
            sent_step("close-out", "done", 60 + 120),
            sent_step("fixes", "done", 300, ["sess-wrap-1"],
                      label="Fixes · 1 landed")]]
        state = load_state(w.slice_dir)
        assert [s["code"] for s in state["progress"]] == ["wrap-up"]
        [entry] = json.loads((w.slice_dir / "debrief.json").read_text())[
            "entries"]
        assert (entry["step"], entry["section"]) == ("fixes", "Fixes")


def test_a_fixes_pass_relaunched_after_an_interrupt_keeps_one_fixes_step():
    """The interrupt banks `fixes` and lets the close-out's clock run
    again, the relaunch starts the same step with the time it ran kept,
    and the close-out counts the time between the two, the session's
    own."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            fake_clock() as clock:
        w = pass_world(tmp)
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        clock[0] += timedelta(seconds=10)

        def cut(loop):
            clock[0] += timedelta(seconds=100)
            raise KeyboardInterrupt

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, cut)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert fixes_to_exit(r) == 130
        close, fixes = load_state(w.slice_dir)["close_out_progress"]
        assert (fixes["state"], fixes["spent"]) == ("active", 100)
        assert "started" not in fixes
        assert "paused" not in close and close["spent"] == 10
        clock[0] += timedelta(seconds=30)           # the session relaunches
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(advancing(clock, 200),
                                                   fix_in(w.repo, "B1")))])
        r.wrap_up_sessions.append({})       # its session is the second
        assert fixes_to_exit(r) == 0
        steps = load_state(w.slice_dir)["close_out_progress"]
        assert [(s["code"], s["state"]) for s in steps] == [
            ("close-out", "active"), ("fixes", "done")]
        assert steps[1]["duration"] == 300
        assert steps[1]["conversations"] == ["sess-wrap-1", "sess-wrap-2"]
        with pilot():
            close_out_step(w.slice_dir, "done")
        assert load_state(w.slice_dir)["close_out_progress"][0][
            "duration"] == 10 + 30


# -- the driver counts each suite's tests (D7) ---------------------------------
#
# The operator ruled (2026-11-16) that the driver reads each suite's test count
# from its own gate log as the gate ends, and keeps it in the gate's record and
# in each sweep row: `test_counts`, only where a count was read.

def counts_raise(text, component=None):
    raise ValueError("the reader broke")


def test_a_sweep_test_row_keeps_the_tests_its_log_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [], repo_root=repo, outputs={
            ("backend", "test"): kc_pytest_out("backend", 12),
            # a summary in a lint's output is never a test count
            ("backend", "lint"): "==== 3 passed in 0.1s ====\n",
            ("frontend", "test"): "frontend: cexec x pnpm test    [  OK  ]\n"})
        sweep, _ = run_sweep(r, repo, {"backend": Path(repo),
                                       "frontend": Path(repo)})
        assert sweep["outcome"] == "green"
        assert sweep_row(sweep, "backend")["test_counts"] == [
            counted(repo, "backend", 12)]
        for component, verb in (("backend", "lint"), ("backend", "build"),
                                ("frontend", "test"), ("frontend", "lint")):
            assert "test_counts" not in sweep_row(sweep, component, verb)
        assert r.state["gate_sweep"] == sweep
        kept = json.loads((rec.of(slice_dir) / "sweeps" / "r1.json")
                          .read_text())
        assert sweep_row(kept, "backend")["test_counts"] == [
            counted(repo, "backend", 12)]


def test_a_doc_gate_keeps_the_tests_each_component_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo = make_slice(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.state = {"history": []}

        def fake_exec(argv, log_file):
            if argv[2] == "test":
                log_file.write(kc_pytest_out("backend", 12)
                               + kc_pytest_out("frontend", 5))
            else:
                log_file.write("==== 3 passed in 0.1s ====\n")
            return 0

        loop._doc_gate_exec = fake_exec
        green, log_path = loop._run_doc_gate({"gate_runs": 0})
        assert green
        row = loop.state["history"][-1]
        assert row["outcome"] == "green"
        assert row["test_counts"] == [counted(repo, "backend", 12),
                                      counted(repo, "frontend", 5)]
        kept = json.loads((rec.of(slice_dir) / "gates" / "doc-gate_1.json")
                          .read_text())
        assert kept == {**row, "log": str(log_path)}
        # a test that counted nothing: no field
        loop._doc_gate_exec = lambda argv, log_file: 0
        assert loop._run_doc_gate({"gate_runs": 0})[0]
        assert "test_counts" not in loop.state["history"][-1]


class WrapCountsLoop(ScriptedLoop):
    """ScriptedLoop whose wrap-up gate prints a pytest summary per
    component."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        log_file.write(kc_pytest_out("chart", 4))
        return rc_


def test_a_wrap_up_gate_keeps_the_tests_its_command_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = WrapCountsLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                           wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        [gate] = rows_of(slice_dir, "wrap-up-gate")
        assert gate["outcome"] == "green"
        assert gate["test_counts"] == [counted(sib, "chart", 4)]
        kept = json.loads((rec.of(slice_dir) / "gates"
                           / "wrap-up-gate_1.json").read_text())
        assert kept["test_counts"] == gate["test_counts"]


def test_a_reader_that_raises_leaves_no_count_and_every_outcome_recorded():
    with tempfile.TemporaryDirectory() as tmp, \
            patched(labeller_tools, kc_test_counts=counts_raise):
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [], repo_root=repo, outputs={
            (PROJECT, "test"): kc_pytest_out(PROJECT, 12)})
        sweep, _ = run_sweep(r, repo)
        assert sweep["outcome"] == "green"
        assert all("test_counts" not in row for row in sweep["results"])
        r.state["history"] = []
        r._doc_gate_exec = lambda argv, log_file: log_file.write(
            kc_pytest_out(PROJECT, 12)) and 0
        green, _ = RunLoop._run_doc_gate(r, {"gate_runs": 0})
        assert green and r.state["history"][-1]["outcome"] == "green"
        assert "test_counts" not in r.state["history"][-1]
    with tempfile.TemporaryDirectory() as tmp, \
            patched(labeller_tools, kc_test_counts=counts_raise):
        slice_dir, repo = make_slice(tmp)
        r = KcCountsLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo, outputs={
            (PROJECT, "test"): kc_pytest_out(PROJECT, 12)})
        assert run_to_exit(r) == 0
        [entry] = load_state(slice_dir)["phases"]["1"]["gate_projects"]
        assert entry["outcome"] == "green" and "test_counts" not in entry


# -- Refactoring: what the run grew, split before the full test run ------------
#
# Once the plan's last phase has merged, the refactor check counts the files
# the stage repo's `[refactor]` table holds; each Target holding one gets a
# split phase, and once those merged the check counts again: a file still a
# finding is a decision for the operator. The check is faked (`counting`)
# but where a test says otherwise: it has its own suite.

Finding = run_loop.refactor_check.Finding


def over(path, value=1512, repo="repo", bar=1000):
    """A finding of the refactor check: `path` over the line limit."""
    return Finding(repo=repo, path=path, kind="file_lines", value=value,
                   bar=bar)


def counting(*answers):
    """`refactor_check.check`, faked: each call takes the next answer — the
    findings, or an exception it raises — and finds nothing once they are
    spent; `calls` holds each call's (root, spec_root)."""
    queue = list(answers)

    def check(root, *, spec_root=None):
        check.calls.append((Path(root), spec_root))
        answer = queue.pop(0) if queue else []
        if isinstance(answer, BaseException):
            raise answer
        return list(answer)
    check.calls = []
    return check


LIMIT_RC = rc() + '[refactor]\nmax_lines = 1000\npaths = ["**/*.py"]\n'


def spawn_kinds(loop):
    """Each dispatch's (role, phase, kind), as `_spawn` is given them."""
    kinds = []
    spawn = loop._spawn

    def spy(role, prompt, cwd, verdict_path, phase_id, round_, **kw):
        kinds.append((role, phase_id, kw.get("kind")))
        return spawn(role, prompt, cwd, verdict_path, phase_id, round_, **kw)
    loop._spawn = spy
    return kinds


def test_with_no_refactor_table_a_run_counts_nothing_and_tells_no_limit():
    """The real check, over a config with no `[refactor]` table: nothing is
    appended, nothing logged, no writer told a limit — and the record says
    the step ran, so it never counts later in the run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["refactor"] == {"phases": {}, "left": None}
        assert state["known_phases"] == ["1"]
        assert state["appended_phases"] == []
        assert not any("split" in " ".join(c) for c in r.fake_git.specs_ops())
        assert "[refactor]" not in (slice_dir / "log.txt").read_text()
        assert all("line limit" not in p for _, p in r.prompts)


def test_the_files_over_the_limit_get_a_split_phase_per_target():
    """One phase per Target holding a finding, at the plan's end, from the
    check's own title and text: a repo file's Target is the component that
    holds it, as the gate maps a diff, and a spec page's the spec repo as a
    plan names it. Committed in the spec repo, it spends no generation and
    is no `appended_phases` entry; it runs like any phase, on the code-writer's
    first-round contract, and the slice review reads it with the rest."""
    found = [over("README.md"), over("frontend/App.tsx", 1210),
             over("frontend/big.ts", 1050),
             over("design/database.md", 2400, repo="spec")]
    check = counting(found)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check), \
            patched(kc_environment, load_project_dirs=split_components):
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First phase", "frontend")])
        r = ScriptedLoop(slice_dir, [V["exec_done"]] * 4
                         + [V["review_signoff"], *TAIL], repo_root=repo)
        kinds = spawn_kinds(r)
        assert run_to_exit(r) == 0 and not r.script
        specs = (Path(tmp) / "specs").resolve()
        assert check.calls == [(repo, specs), (repo, specs)]
        state = load_state(slice_dir)
        targets = {"2": ("root", found[:1]), "3": ("frontend", found[1:3]),
                   "4": ("../specs", found[3:])}
        assert state["refactor"] == {
            "phases": {pid: {"target": target,
                             "findings": [refactor_split.finding_record(f)
                                          for f in mine],
                             "appended": True}
                       for pid, (target, mine) in targets.items()},
            "left": []}
        plan = (slice_dir / "plan.md").read_text()
        for pid, (target, mine) in targets.items():
            section = plan_phases.phase_section_text(plan, pid)
            assert section.startswith(
                f"### P{pid} — Split the files over 1,000 lines in {target}"
                " ✅ DONE")
            assert f"Target: {target}" in section
            assert run_loop.refactor_check.phase_text(mine) in section
        assert plan.index("### P1") < plan.index("### P2") \
            < plan.index("### P3") < plan.index("### P4")
        assert any(c[2] == "commit" and "append split phases P2, P3, P4 for "
                   "the refactor check's findings" in c[-1]
                   for c in r.fake_git.specs_ops())
        assert "appended split phase(s) P2, P3, P4 to the plan" \
            in (slice_dir / "log.txt").read_text()
        assert state["generation"] == 0
        assert state["appended_phases"] == []
        assert state["known_phases"] == ["1", "2", "3", "4"]
        assert all(state["phases"][pid]["status"] == "merged"
                   for pid in targets)
        assert ("code-writer", "3", "first") in kinds
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert flat(writers[2]).startswith(
            "Execute phase P3 of slice 074_test_slice: implement exactly "
            "that phase. Its Target is frontend;")
        # every split phase ran before the full test run, and the one review
        # read them all
        assert [role for role, *_ in r.spawned] == [
            "code-writer"] * 4 + ["code-reviewer", "doc-writer",
                                  "test-agent"]
        assert state["review"]["reviewed"] == ["1", "2", "3", "4"]
        steps = [s["code"] for s in state["progress"]]
        assert steps.index("P4.code") < steps.index("sweep")
        p3 = next(s for s in state["progress"] if s["code"] == "P3.code")
        assert (p3["label"], p3["kind"]) == (
            "P3 · Split the files over 1,000 lines in frontend",
            "code-writer")
        assert "4 phases (1 planned, P2, P3, P4 appended)" \
            in close_out_document.run_header(state)


def test_a_file_the_split_phases_left_over_is_a_decision_for_the_operator():
    """The count after the split phases appends no second phase: each file
    it still finds is one decision in the close-out report, written by the
    driver — exclude it, the check's own waiver, or split it — routed to the
    operator, either answer a `fix now` for the fixes pass."""
    big, page = over("src/big.py"), over("design/database.md", 2400,
                                         repo="spec")
    check = counting([big, page], [over("src/big.py", 1100), page])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]] * 3
                         + [V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(check.calls) == 2
        state = load_state(slice_dir)
        assert state["known_phases"] == ["1", "2", "3"]
        assert state["refactor"]["left"] == [
            {**refactor_split.finding_record(over("src/big.py", 1100)),
             "reported": True},
            {**refactor_split.finding_record(page), "reported": True}]
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [(e["id"], e["kind"]) for e in entries] == [
            ("D1", "decision"), ("D2", "decision")]
        mine, spec = entries
        assert mine["headline"] == \
            "Exclude `src/big.py` from the line limit, or split it?"
        assert spec["headline"] == ("Exclude the spec repo's "
                                    "`design/database.md` from the line "
                                    "limit, or split it?")
        assert [o["label"] for o in mine["options"]] == ["Exclude it",
                                                         "Split it"]
        assert mine["recommend"] == "Exclude it"
        assert all(o["line"].startswith("Fix now: ") for o in mine["options"])
        assert ('add `"src/big.py"` to `exclude` in `.aiworkflowrc`\'s '
                "`[refactor]` table") in mine["options"][0]["line"]
        assert ("narrow `spec_paths` in `.aiworkflowrc`'s `[refactor]` table "
                "so that it no longer names `design/database.md`") \
            in spec["options"][0]["line"]
        body = flat(" ".join(mine["body"]))
        assert body.startswith(
            "After the split phase P2 the count still finds it: `src/big.py`: "
            "1,100 lines, over the limit of 1,000.")
        assert "P2's done-record in `plan.md`" in body
        assert "the split phase P3" in " ".join(spec["body"])
        assert mine["consequence"] == run_loop.refactor_check.left_over(
            over("src/big.py", 1100)).consequence
        assert mine["evidence"] == "witnessed"
        assert mine["labels"] == {**refactor_split.LEFT_OVER_LABELS,
                                  "repo": repo.name}
        assert [close_out_routes.route(e, close_out_slices.touched_repos(slice_dir))[0]
                for e in entries] == ["operator:decision"] * 2
        assert "counted again after the split phases: 2 finding(s) left" \
            in (slice_dir / "log.txt").read_text()


def test_a_resume_neither_appends_the_split_phases_nor_counts_twice():
    """A run stopped after the split phases went on record — here at their
    commit — appends no section twice; a resume after the second count
    neither counts again nor enters its file twice."""
    check = counting([over("src/big.py")], [over("src/big.py", 1100)])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        message = ("slice 074: append split phases P2 for the refactor "
                   "check's findings")
        r.fake_git.fails.add(("-C", str(slice_dir), "commit", "-m", message))
        assert run_to_exit(r) == 3
        state = load_state(slice_dir)
        assert state["refactor"]["phases"]["2"]["appended"] is False
        assert len(check.calls) == 1

        r2 = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "stop"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 3 and not r2.script
        plan = (slice_dir / "plan.md").read_text()
        assert plan.count("### P2 — Split the files over 1,000 lines") == 1
        state = load_state(slice_dir)
        assert state["refactor"]["phases"]["2"]["appended"] is True
        assert state["appended_phases"] == []
        assert len(check.calls) == 2

        r3 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r3) == 0 and not r3.script
        assert len(check.calls) == 2
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [e["headline"] for e in entries if e["kind"] == "decision"] \
            == ["Exclude `src/big.py` from the line limit, or split it?"]
        assert load_state(slice_dir)["known_phases"] == ["1", "2"]


def test_a_function_finding_keeps_its_name_and_lines_across_a_resume():
    """state.json keeps the check's own record of a finding: a resume
    appends the phase and enters the decision from it alone, the function's
    name and lines kept, and the log names the function."""
    rc_ = run_loop.refactor_check
    function = Finding(repo="repo", path="src/app.py",
                       kind=rc_.FUNCTION_COMPLEXITY, value=41, bar=35,
                       function="handle", line=10, end=90)
    left = Finding(repo="repo", path="src/app.py",
                   kind=rc_.FUNCTION_COMPLEXITY, value=38, bar=35,
                   function="handle", line=12, end=80)
    check = counting([function], [left])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        message = ("slice 074: append split phases P2 for the refactor "
                   "check's findings")
        r.fake_git.fails.add(("-C", str(slice_dir), "commit", "-m", message))
        assert run_to_exit(r) == 3
        [record] = load_state(slice_dir)["refactor"]["phases"]["2"]["findings"]
        assert (record["function"], record["line"], record["end"]) == (
            "handle", 10, 90)

        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        section = plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2")
        assert section.startswith(
            "### P2 — Cut the functions at complexity 35 or over in ")
        assert rc_.phase_text([function]) in section
        assert load_state(slice_dir)["refactor"]["left"] == [
            {**refactor_split.finding_record(left), "reported": True}]
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [e["headline"] for e in entries if e["kind"] == "decision"] \
            == ["Allow `handle` in `src/app.py` (line 12) to stay whole, or "
                "cut it?"]
        log = (slice_dir / "log.txt").read_text()
        assert "— `src/app.py` `handle`" in log
        assert ("1 finding(s) left, each a decision in the close-out report "
                "— `src/app.py` `handle`") in log


def test_a_check_error_with_a_fix_carries_it_to_the_bail_and_the_refusal():
    """The check's own fix rides under its message: in the bail's details,
    and in the refusal of a plan with no phases, before what was said."""
    missing = run_loop.refactor_check.CheckError(
        run_loop.refactor_check.QLTY_MISSING,
        fix=run_loop.refactor_check.QLTY_MISSING_FIX)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=counting(missing)):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"] == (
            "the refactor check could not count after the plan's last phase: "
            f"{missing} — fix it, then resume\n{missing.fix}")
    failed = run_loop.refactor_check.CheckError(
        "qlty could not run in /repo (rc=99).", "Error: no config\n",
        fix="Run it to see qlty's error.")
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=counting(failed)):
        slice_dir, repo = no_phase_slice(tmp)
        code, err = refused_at_preflight(slice_dir, repo)
        assert code == 2
        assert ("could not count: qlty could not run in /repo (rc=99).\n"
                "  Run it to see qlty's error.\n  Error: no config") in err

def test_a_count_that_cannot_count_bails_and_the_resume_counts_again():
    """Never a silent pass: a glob git refuses, or a config the run's own
    phase broke, stops the run `protocol_failure` with what to fix, and the
    resume counts again."""
    refused = run_loop.refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths` in "
        "`.aiworkflowrc`'s `[refactor]` table. Fix the glob it names.",
        "fatal: bad pathspec\n")
    check = counting(refused)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            "the refactor check could not count after the plan's last phase: "
            "`git ls-files` in /repo refused the globs")
        assert "fix it, then resume\nfatal: bad pathspec" in bail["details"]
        assert "refactor" not in load_state(slice_dir)

        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert len(check.calls) == 2
    # the real check, over a config the slice's phase broke
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        broken = rc() + "[refactor]\nmax_lines = 0\npaths = [\"*.py\"]\n"
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], rewrites_rc(broken))],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "`refactor.max_lines`" in bail["details"]
        (repo / ".aiworkflowrc").write_text(rc())
        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert load_state(slice_dir)["refactor"] == {"phases": {},
                                                     "left": None}


def test_the_code_writer_is_told_the_line_limit_read_at_its_dispatch():
    """Wherever the stage repo's table is on, as it reads at the dispatch:
    P1's writer adds the table, so P2's writer is told the limit and P1's
    was not. Only the code-writer is told: it is guidance for what it
    writes, and no other role writes code in a phase."""
    check = counting()
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                  ("2", "Second")])
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], rewrites_rc(LIMIT_RC)),
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        line = run_loop.LIMIT_LINE.format(max_lines=1000)
        assert "A file you create stays within 1,000 lines" in line
        first, second = [p for role, p in r.prompts if role == "code-writer"]
        assert line not in first and line in second
        assert all(line not in p for role, p in r.prompts
                   if role != "code-writer")
        assert len(check.calls) == 1


# A plan with no phases — the one /dev:refactor writes — is Refactoring's
# to plan: preflight lets it start where the check finds something, and the
# run reaches the step at once.

NO_PHASES_PLAN = ("# Slice 074 — split what is over the line limit\n\n"
                  "## Requirements / rulings\n\n"
                  "- R1: split every file over the line limit\n\n"
                  "## Not in scope\n\n- anything else\n")


def no_phase_slice(tmp, **kw):
    """make_slice's slice, its plan the one /dev:refactor writes."""
    slice_dir, repo = make_slice(tmp, **kw)
    (slice_dir / "plan.md").write_text(NO_PHASES_PLAN)
    return slice_dir, repo


def refused_at_preflight(slice_dir, repo):
    """A fresh run of the slice: (its exit code, its stderr), the run
    having spawned nothing and written no state.json."""
    r = ScriptedLoop(slice_dir, [], repo_root=repo)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = run_to_exit(r)
    assert r.spawned == [] and not (slice_dir / "state.json").exists()
    return code, err.getvalue()


def test_a_plan_with_no_phases_starts_at_the_split_step():
    """Preflight counts and, finding a file over the limit, lets the run
    start, recording nothing; Refactoring counts for itself and appends
    its phase, which runs like any phase and merges, the count after it finds
    nothing left, and the run goes on to its full test run."""
    big = over("src/big.py")
    check = counting([big], [big], [])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, repo = no_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        kinds = spawn_kinds(r)
        assert run_to_exit(r) == 0 and not r.script
        specs = (Path(tmp) / "specs").resolve()
        assert check.calls == [(repo, specs)] * 3
        state = load_state(slice_dir)
        assert state["refactor"] == {
            "phases": {"1": {"target": PROJECT,
                             "findings": [refactor_split.finding_record(big)],
                             "appended": True}},
            "left": []}
        assert state["known_phases"] == ["1"]
        assert state["appended_phases"] == [] and state["generation"] == 0
        assert state["phases"]["1"]["status"] == "merged"
        plan = (slice_dir / "plan.md").read_text()
        assert plan.startswith(NO_PHASES_PLAN.rstrip("\n"))
        section = plan_phases.phase_section_text(plan, "1")
        assert section.startswith(
            f"### P1 — Split the files over 1,000 lines in {PROJECT} ✅ DONE")
        assert f"Target: {PROJECT}" in section
        assert run_loop.refactor_check.phase_text([big]) in section
        assert ("code-writer", "1", "first") in kinds
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "doc-writer", "test-agent"]
        assert state["review"]["reviewed"] == ["1"]
        steps = [s["code"] for s in state["progress"]]
        assert steps.index("P1.code") < steps.index("sweep")
        log = (slice_dir / "log.txt").read_text()
        assert ("[refactor] the plan has no phases: the refactor check finds "
                "1 finding(s), which the refactoring plans") in log
        assert "appended split phase(s) P1 to the plan" in log
        assert "counted again after the split phases: nothing left" in log


def test_a_plan_with_no_phases_and_nothing_to_split_is_refused():
    """No `[refactor]` table (the real check), or no file over its limit: a
    plan with no phases has nothing to run, and preflight says both."""
    for check in (run_loop.refactor_check.check, counting([])):
        with tempfile.TemporaryDirectory() as tmp, \
                patched(run_loop.refactor_check, check=check):
            slice_dir, repo = no_phase_slice(tmp)
            code, err = refused_at_preflight(slice_dir, repo)
            assert code == 2
            plan = (slice_dir / "plan.md").resolve()
            assert (f"Error: {plan} has no `### P<id> — <title>` phases, and "
                    "the refactor check finds nothing for the run's "
                    "refactoring to plan.") in err


def test_a_plan_with_no_phases_whose_check_cannot_count_is_refused():
    """A glob git refuses, with what git said, or a table that does not
    load: preflight refuses with the check's own words, never a pass."""
    refused = run_loop.refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths` in "
        "`.aiworkflowrc`'s `[refactor]` table. Fix the glob it names.",
        "fatal: bad pathspec\n")
    broken = run_loop.project_config.ConfigError(
        "`refactor.max_lines` must be a positive integer")
    for answer, said in ((refused, "`git ls-files` in /repo refused the "
                                   "globs of `paths`"),
                         (broken, "`refactor.max_lines` must be a positive "
                                  "integer")):
        check = counting(answer)
        with tempfile.TemporaryDirectory() as tmp, \
                patched(run_loop.refactor_check, check=check):
            slice_dir, repo = no_phase_slice(tmp)
            code, err = refused_at_preflight(slice_dir, repo)
            assert code == 2 and len(check.calls) == 1
            assert ("phases, and the refactor check, whose findings the run's "
                    f"refactoring would plan, could not count: {said}") in err
            # what git said rides under the message, indented
            assert ("Fix the glob it names.\n  fatal: bad pathspec" in err) \
                == (answer is refused)


def dry_run_no_phases(tmp, check, components=None):
    """(exit code, stdout, stderr) of a dry run of a plan with no phases,
    the check faked by `check`, from a code repo with an `.aiworkflowrc`;
    and the slice folder."""
    slice_dir, _ = no_phase_slice(tmp, repo=False)
    root = dry_run_repo(tmp)
    (root / ".aiworkflowrc").write_text(rc())
    loop = RunLoop(slice_dir, resume=False)
    # the suite's spec tree is no git repo: its root, as git would say it
    loop._spec_root = (Path(tmp) / "specs").resolve()
    with patched(run_loop.refactor_check, check=check), \
            patched(kc_environment, load_project_dirs=components
                    or kc_environment.load_project_dirs):
        return (*dry_run_from(loop, root), slice_dir)


def test_a_dry_run_of_a_plan_with_no_phases_lists_the_split_phases():
    """What `/dev:run-slice` reads the repos a run pushes from: a phase per
    Target Refactoring will append, by the check's title, each with the
    Target line a pending phase gets — and nothing written."""
    found = [over("README.md"), over("frontend/App.tsx", 1210),
             over("design/database.md", 2400, repo="spec")]
    check = counting(found)
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err, slice_dir = dry_run_no_phases(
            tmp, check, components=split_components)
        root, specs = Path(tmp) / "repo", (Path(tmp) / "specs").resolve()
        assert code == 0, err
        assert check.calls == [(root, specs)]
        assert out.splitlines() == [
            "slice 074_test_slice: 0 phase(s)",
            "  split  Split the files over 1,000 lines in root",
            f"        target=root [project]  root={root}  gate: kc project "
            "test --project root (else every other component's own when it "
            "runs nothing)",
            "  split  Split the files over 1,000 lines in frontend",
            f"        target=frontend [project]  root={root}  gate: kc "
            "project test --project frontend",
            "  split  Split the files over 1,000 lines in ../specs",
            f"        target=../specs [sibling]  root={specs}  gate: python3 "
            f"{plugin_install.TOOLS_DIR / 'spec_check.py'} --base <the phase's "
            "base> <its worktree>"]
        assert (slice_dir / "plan.md").read_text() == NO_PHASES_PLAN
        assert sorted(p.name for p in slice_dir.iterdir()) == [
            "plan.md", "verification.json"]


def test_a_dry_run_of_a_plan_with_no_phases_and_nothing_to_split_fails():
    """Nothing found, or a count that cannot be made: a plan problem, exit 2,
    as preflight would refuse the run. A plan with phases is not counted."""
    refused = run_loop.refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths`.",
        "fatal: bad pathspec\n")
    for answer, problem in (
            ([], "  - no phases, and the refactor check finds nothing for "
                 "the refactoring to plan"),
            (refused, "  - no phases, and the refactor check could not "
                      "count: `git ls-files` in /repo refused the globs of "
                      "`paths`.\n    fatal: bad pathspec")):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err, _ = dry_run_no_phases(tmp, counting(answer))
            assert code == 2
            assert out == "slice 074_test_slice: 0 phase(s)\n"
            assert f"plan problems:\n{problem}\n" in err
    check = counting([over("src/big.py")])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(run_loop.refactor_check, check=check):
        slice_dir, _ = make_slice(tmp, repo=False)
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                      dry_run_repo(tmp))
        assert code == 0, err
        assert check.calls == [] and "split" not in out


def test_a_crash_before_the_first_test_is_not_the_red_the_base_counts():
    """The base's runner says how many of its tests failed, and names none.
    Taken for the same red, the crash is entered as older than the phase and
    goes out with it."""
    exits = kc_said(PROJECT, "FAILED", *GOLDEN_EXIT)
    green = kc_said(PROJECT, "  OK  ", "==== 88 passed in 80.1s ====")
    counts = kc_said(PROJECT, "FAILED",
                       "==== 1 failed, 87 passed in 80.1s ====")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = listing_run(
            tmp, FIXED, loop=PrintingLoop,
            suites=one_suite([(1, None), (0, None)], whole_base=[(1, None)]),
            prints={(PROJECT, "gate"): [exits, green],
                    (PROJECT, "whole base"): [counts]})
        assert code == 0 and not r.script
        measured = measurement(slice_dir)
        assert measured["base"] == {APP_TEST: "other_red"}
        assert not measured["older"] and len(fixer_rows(slice_dir)) == 1


def test_the_pages_of_a_doc_writer_that_was_taken_up_again_are_still_its_own():
    """It had committed one before the stop and none after, and then hands back
    `blocked`. Taken for a commit by hand, the page went into the base, and out,
    beside those of the writer that starts afresh."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        stopped_in_the_docs(slice_dir, repo, sib, "sess-crashed")
        r = RealGitLoop(slice_dir, [("doc-writer", {
            "outcome": "blocked", "summary": "the guide is down"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 3
        r = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                              "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/all.md", "all\n",
                                             "docs: all of it")),
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert real_log(repo) == ["docs: all of it", "P3: the gap",
                                    "P1: the app", "init"]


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
