"""Tests for run_rulings — a plan's push holds and its driver rulings, and what each has the
run do.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_rulings.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
import plan_rulings  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched, run_loop  # noqa: E402
from testkit_gate import KcExitLoop  # noqa: E402
from testkit_github import fake_clone  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, dry_run_repo, run_to_exit  # noqa: E402
from testkit_script import FIXER_IN_SLICE, mends  # noqa: E402
from testkit_slice import (  # noqa: E402
    GITHUB,
    entries_in_full,
    held_sibling_slice,
    kc_lists,
    load_report,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
    reviews_of,
    ruled_plan,
    sibling_phase_slice,
)

# -- push holds: a repo the plan forbids this run to push ---------------------
#
# Slice 135's plan carried an operator ruling holding `../HelmCharts` (its
# push deploys dev and prd together). The test agent honoured it, the driver
# had no representation for it, and the run's only two exits were violate the
# ruling or bail — it bailed, and the push happened anyway 38s later.

def _never_nudge(*a, **kw):
    raise AssertionError("a held repo must never be nudged")


def test_a_held_sibling_is_reported_not_nudged():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "2"
        r._nudge = _never_nudge
        assert run_to_exit(r) == 0
        report = entries_in_full(slice_dir)
        assert "Push Sibling by hand when its hold lifts" in report
        assert "a push deploys dev and prd together" in report
        assert "**Proposal:** Push it when the hold lifts." in report
        assert load_state(slice_dir)["holds_reported"] == [str(sib)]
        # nor does the driver push it, or the invoking repo's docs
        assert not r.fake_git.mutations("push")


def test_a_hold_the_plan_loop_seeded_is_noted_not_entered_twice():
    # The plan loop enters the hold at planning's exit 0 under the headline
    # the push check writes; the run adds its word to that entry instead.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        close_out_store.init_report(slice_dir)
        close_out_store.append_entry(
            slice_dir, "Outstanding actions",
            "Push Sibling by hand when its hold lifts", "seeded at planning",
            consequence="c", provenance="read — seeded by the plan loop")
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "2"
        r._nudge = _never_nudge
        assert run_to_exit(r) == 0
        assert (slice_dir / "close-out.md").read_text().count(
            "Push Sibling by hand when its hold lifts") == 1
        report = entries_in_full(slice_dir)
        assert report.count("Push Sibling by hand when its hold lifts") == 1
        assert "seeded at planning" in report
        assert "driver, push check" in report and "held as planned" in report
        assert load_state(slice_dir)["holds_reported"] == [str(sib)]


def test_a_held_repo_already_on_origin_owes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r._nudge = _never_nudge
        assert run_to_exit(r) == 0
        assert load_state(slice_dir).get("holds_reported", []) == []
        assert "hold lifts" not in load_report(slice_dir)


def test_an_unheld_repo_is_still_nudged_beside_a_held_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "2"
        r.fake_git.unpushed[str(repo)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            r.fake_git.unpushed.pop(str(repo))

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1
        assert str(repo) in nudges[0]
        assert str(sib) not in nudges[0], "the held repo is not asked for"


def test_the_test_phase_dispatch_names_the_held_repos():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r._nudge = _never_nudge
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert "The plan holds these repos" in prompt
        assert "  - ../Sibling — a push deploys dev and prd together" in prompt


def test_no_holds_leaves_the_test_dispatch_as_it_was():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert "The plan holds these repos" not in prompt
        assert "\n\nDeterministic fact from the driver" in prompt


def test_a_held_primary_repo_takes_the_docs_and_is_reported_not_nudged():
    """The invoking repo held: the docs are merged into its base with the
    rest, and it is reported, neither nudged nor pushed."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            f"# plan\n\n## Push holds\n\n- {PROJECT} — prd rolls on this "
            "push\n\n" + phase_section("1", "First phase"))
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "3"
        r._nudge = _never_nudge
        assert run_to_exit(r) == 0
        assert not r.fake_git.mutations("push")
        # rebased onto the LOCAL base: a held repo's origin is behind by
        # everything the slice landed
        rebases = r.fake_git.mutations("rebase")
        assert rebases and rebases[-1][1] == ("rebase", "main")
        assert "Push repo by hand when its hold lifts" in load_report(slice_dir)


def test_an_unresolvable_hold_is_a_plan_structure_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n## Push holds\n\n- ../Nope — held\n\n"
            + phase_section("1", "First phase"))
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plan_doc" and bail["question"] is True
        assert "push hold `../Nope`" in bail["details"]


# -- driver rulings -------------------------------------------------------------
#
# `## Driver rulings` is the operator overriding a fixed rule of the loop for
# one target: a gate the environment cannot run (waived, with the substitute
# that proves it instead), a red that predates the slice (accepted), prd for
# a repo the slice must roll. Before it, an unrunnable suite spent the fix
# cap and bailed `gate_red` at every phase, and the operator's only lever was
# hand-editing state.json.

GATE_RULING = "gate app — Jenkins validation build — suites need Postgres"


def test_an_unresolvable_ruling_is_a_plan_structure_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "gate ../Nope — Jenkins — no suite here")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plan_doc" and bail["question"] is True
        assert "driver ruling `gate ../Nope`" in bail["details"]


def test_a_ruling_covers_its_component_its_repo_or_a_whole_repo_target():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        sib = make_sibling(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)

        def ruling(target, kind="project", root=repo):
            return (plan_rulings.Ruling("gate", target, "why"),
                    gate_commands.ResolvedTarget(target, kind, root, None, root))

        app, web = ruling("app"), ruling("web")
        whole = ruling("../Sibling", "sibling", sib)
        # a component ruling covers that component alone
        assert r._covering([app], repo, "app") is app[0]
        assert r._covering([app], repo, "web") is None
        assert r._covering([app], sib, "app") is None
        # a repo-level ruling covers every component of its repo
        assert r._covering([whole], sib, "anything") is whole[0]
        # a whole-repo target is covered by any ruling in that repo
        assert r._covering([web], repo, None) is web[0]
        # the component's own ruling wins over a repo-level one
        repo_wide = ruling("../repo", "sibling", repo)
        assert r._covering([repo_wide, app], repo, "app") is app[0]


def test_a_ruling_on_a_component_of_an_app_in_another_repo():
    """The repo ends at the first colon after it, however it is written, and
    the ruling is on that component alone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        sib = make_sibling(tmp)
        clone, _, patch = fake_clone(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        names = ["root", "core:backend", "core:web"]
        with patch, patched(kc_environment, load_project_dirs=kc_lists(
                Sibling=names, Widget=names)):
            for path, root in (("../Sibling", sib), (str(sib), sib),
                               (GITHUB, clone)):
                rulings, errors = r._rulings(
                    "## Driver rulings\n\n"
                    f"- gate {path}:core:backend — none — no Postgres\n")
                assert errors == [], path
                [(_, target)] = rulings
                assert (target.name, target.kind, target.git_root) == (
                    "core:backend", "project", root.resolve()), path
                assert [r._covering(rulings, root, name) is not None
                        for name in names] == [False, True, False], path
                # an app is no component of its repo
                [error] = r._rulings("## Driver rulings\n\n"
                                     f"- prd {path}:core — why\n")[1]
                assert "`core` is no `kc project list` component" in error


def test_a_waived_phase_gate_runs_nothing_and_says_why():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING)
        # a red gate would spend a fix round: waived, it is never run
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False] * 4)
        assert run_to_exit(r) == 0
        assert not r.script, "no fix round was spawned"
        assert r.gate_calls == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and ps["gate_fix_rounds"] == 0
        assert not ps.get("gate_green_commit")
        writer = next(p for role, p in r.prompts
                      if role == "code-writer").replace("\n", " ")
        assert ("The driver's test gate for app is waived by the operator's "
                "ruling in plan.md's `## Driver rulings` (substitute: Jenkins "
                "validation build — suites need Postgres)") in writer
        assert "is not this phase's to fix" in writer
        assert "waived by plan.md's `## Driver rulings`" \
            in (slice_dir / "log.txt").read_text()
        events = entries_in_full(slice_dir)
        assert events.count("Gate waived by ruling") == 1
        assert "Gate waived by ruling: app — Jenkins validation build" \
            in events
        assert "the driver's phase gate, against `plan.md`'s `## Driver " \
            "rulings`" in events.replace("\n", " ")
        assert load_state(slice_dir)["rulings_reported"] == ["gate app"]


def test_the_merge_re_gate_is_waived_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL],
                       repo_root=repo, gate_rcs=[1] * 4)
        assert run_to_exit(r) == 0
        # the sweep's lint and build ran; no `test` ran anywhere
        assert [argv[2] for argv, _, _ in r.kc_runs] == ["lint", "build"]
        assert not [h for h in load_state(slice_dir)["history"]
                    if h["role"] == "gate"]


def test_a_waived_sweep_test_row_is_not_run_and_lint_build_still_are():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert r.sweep_calls == [(str(repo), PROJECT, "lint"),
                                 (str(repo), PROJECT, "build")]
        state = load_state(slice_dir)
        sweep = state["gate_sweep"]
        test_row = next(row for row in sweep["results"]
                        if row["verb"] == "test")
        assert test_row["outcome"] == "waived" and test_row["green"] is False
        assert test_row["substitute"] == "Jenkins validation build"
        assert sweep["outcome"] == "green"
        row = next(h for h in state["history"] if h["role"] == "sweep")
        assert row["summary"] == "3 command(s) (1 waived by ruling)"
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r.prompts if rl == role)
            flat = prompt.replace("\n", " ")
            assert (f"{PROJECT} test → WAIVED by ruling — substitute: "
                    "Jenkins validation build (suites need Postgres)\n"
                    in prompt)
            assert "Every row that ran and no ruling covers is GREEN" in flat
            assert "Every row that ran is GREEN" not in flat
            assert "it does not block the push" in flat
        test_prompt = next(p for rl, p in r.prompts if rl == "test-agent")
        assert "waive the driver's test gate for these" in test_prompt
        assert ("  - app — substitute: Jenkins validation build — suites "
                "need Postgres") in test_prompt
        # the phase gate reported it first; the sweep adds no second entry
        assert entries_in_full(slice_dir).count("Gate waived by ruling") == 1


def test_an_accepted_red_row_does_not_block():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "accept app lint — red before this slice, "
                              "ANS-99")
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], (*V["exec_done"], mends((PROJECT, "build"))),
            V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={(PROJECT, "lint"), (PROJECT, "build")})
        # build is red too, and no ruling covers it: that row alone is owed
        assert run_to_exit(r) == 0 and not r.script
        [phase] = load_state(slice_dir)["red_phases"].values()
        assert [row["verb"] for row in phase["rows"]] == ["build"]
        [review] = reviews_of(r)
        assert (f"{PROJECT} lint → RED, accepted by ruling (red before this "
                "slice, ANS-99) — ") in review
        assert f"{PROJECT} build → GREEN — " in review
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "accept app lint — red before this slice, "
                              "ANS-99")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo,
                         sweep_reds={(PROJECT, "lint")})
        assert run_to_exit(r) == 0
        # the record keeps what ran; the rulings are applied as it renders
        assert load_state(slice_dir)["gate_sweep"]["outcome"] == "red"
        assert "red_phases" not in load_state(slice_dir)
        for role in ("code-reviewer", "test-agent"):
            flat = next(p for rl, p in r.prompts
                        if rl == role).replace("\n", " ")
            assert "Every row that ran and no ruling covers is GREEN" in flat
            assert "A WAIVED or accepted row is the operator's ruling" in flat
            assert "marked noted" not in flat
        events = entries_in_full(slice_dir)
        assert events.count("Red row accepted by ruling: app lint") == 1
        assert "the driver's sweep" in events


def test_a_ruling_added_after_the_sweep_is_honoured_when_it_is_read():
    """The run on record is not made again for a ruling — across a resume
    too — so the rulings are applied when it is read, not when it ran. The
    operator waives the suite whose red outlived its red phase, and the slice
    goes on to its review over that very record."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_IN_SLICE,
                                      V["exec_done"]], repo_root=repo,
                          sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r1) == 4 and not r1.script
        # the operator rules while the run sits at the bail — on a state
        # an older plugin wrote, without the reported-rulings record
        plan = slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases", f"## Driver rulings\n\n- {GATE_RULING}\n\n## Phases"))
        state = load_state(slice_dir)
        assert state["gate_sweep"]["outcome"] == "red"
        del state["rulings_reported"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo,
                          sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r2) == 0 and not r2.script
        assert r2.sweep_calls == [], "the record is taken as it stands"
        for role in ("code-reviewer", "test-agent"):
            prompt = next(p for rl, p in r2.prompts if rl == role)
            assert (f"{PROJECT} test → WAIVED by ruling (ran RED) — "
                    "substitute: Jenkins validation build") in prompt
        events = entries_in_full(slice_dir)
        assert events.count("Gate waived by ruling: app") == 1
        assert "the driver's sweep" in events


def test_a_withdrawn_gate_ruling_re_runs_the_waived_row():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING)
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "blocked", "summary": "stuck"})]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        assert (str(repo), PROJECT, "test") not in r1.sweep_calls
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "First phase", done=True))
        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        assert (str(repo), PROJECT, "test") in r2.sweep_calls


def test_doc_gate_runs_ruled_verbs_per_component():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING,
                   "accept web lint — red before this slice, ANS-99")
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.project_dirs = {"app": repo, "web": repo}
        loop.state = {"history": []}
        calls = []
        reds = {("lint", "web")}

        def fake_exec(argv, log_file):
            calls.append(" ".join(argv[2:]))
            return 1 if (argv[2], argv[-1]) in reds else 0

        loop._doc_gate_exec = fake_exec
        ds = {"gate_runs": 0}
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "web": Path(cwd)}):
            green, log_path = loop._run_doc_gate(ds)
            assert green
            # a ruling holds for its component alone, the verb still run in
            # the other
            assert calls == ["lint --project app", "lint --project web",
                             "build --project app", "build --project web",
                             "test --project web"]
            text = log_path.read_text()
            assert ("$ kc project test --project app → waived by plan.md's "
                    "`## Driver rulings`") in text
            assert "→ RED, accepted by plan.md's `## Driver rulings`" in text
            assert loop.state["rulings_reported"] == ["accept web lint",
                                                      "gate app"]
            # a red no ruling covers is still red, and still fail-fast
            calls.clear()
            reds.add(("lint", "app"))
            green, _ = loop._run_doc_gate(ds)
            assert not green and calls == ["lint --project app"]


def test_doc_gate_ignores_rulings_on_another_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        make_sibling(tmp)
        ruled_plan(slice_dir, "gate ../Sibling — Jenkins — no Postgres here")
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = repo
        loop.project_dirs = {PROJECT: repo}
        loop.state = {"history": []}
        calls = []
        loop._doc_gate_exec = lambda argv, log_file: calls.append(
            " ".join(argv[2:])) or 0
        green, _ = loop._run_doc_gate({"gate_runs": 0})
        assert green and calls == [
            f"{verb} --project {PROJECT}" for verb in ("lint", "build", "test")]


def test_prd_is_authorized_only_by_a_prd_ruling():
    unchanged = ("  do not ask for permission. Pushing is this phase's, production included,\n"
                 "  wherever the project's deploy path is a push.\n"
                 "  Running a promotion pipeline is operator-gated — assume one wherever the\n"
                 "  project has more than one stage, unless its deploy-operations doc says\n"
                 "  the stages are separate environments with nothing promoted between them;\n"
                 "  nothing here runs it.\n"
                 "- The slice folder")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, GATE_RULING)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for rl, p in r.prompts if rl == "test-agent")
        assert unchanged in prompt
        assert "prd authorized" not in load_report(slice_dir)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        ruled_plan(slice_dir, "prd app — roll prd once dev verifies")
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "blocked", "summary": "stuck"})]
        r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r1) == 3
        prompt = next(p for rl, p in r1.prompts if rl == "test-agent")
        assert "nothing here runs it" not in prompt
        flat = " ".join(prompt.split())
        assert ("nothing promoted between them — except for these targets, which "
                "plan.md's `## Driver rulings` authorize: running their promotion "
                "pipeline is part of this test phase:") in flat
        assert "  - app — roll prd once dev verifies\n- The slice" in prompt
        # the resume dispatches Acceptance again; the entry stays one
        r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r2) == 0
        events = entries_in_full(slice_dir)
        assert events.count("prd authorized by ruling: app") == 1
        assert "the driver's acceptance dispatch" in events


def test_dry_run_prints_the_rulings():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        ruled_plan(slice_dir, GATE_RULING, "accept app lint — ANS-99",
                   "prd ../Nope — nowhere")
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("an unresolvable ruling must exit 2")
        text = out.getvalue()
        assert (f"  ruling  gate app  root={root}  gate waived, substitute: "
                "Jenkins validation build: suites need Postgres") in text
        assert f"  ruling  accept app lint  root={root}  red lint accepted" \
            in text
        assert "  ruling  prd ../Nope  INVALID" in text
        assert "driver ruling `prd ../Nope`" in err.getvalue()


def test_dry_run_reads_a_ruling_on_one_component_of_a_repo_as_the_run_does():
    """`../Sibling:app` is a ruling's target and no phase's."""
    for target, valid in (("../Sibling:app", True), ("../Sibling:nope", False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            plan = slice_dir / "plan.md"
            plan.write_text(plan.read_text() + "\n## Driver rulings\n\n"
                            f"- accept {target} lint — go on\n")
            loop = RunLoop(slice_dir, resume=False)
            loop.repo_root = repo
            out, err = io.StringIO(), io.StringIO()
            with patched(kc_environment, load_project_dirs=kc_lists(
                    repo=["app"], Sibling=["app", "lib"])), \
                    contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                loop.project_dirs = kc_environment.load_project_dirs(repo)
                _, errors = loop._rulings(plan.read_text())
                try:
                    run_loop.cmd_dry_run(loop)
                    code = 0
                except SystemExit as e:
                    code = e.code
            assert (code == 0) is valid is (not errors), target
            assert (f"  ruling  accept {target} lint  root={sib}  red lint "
                    "accepted: go on" in out.getvalue()) is valid
            assert all(f"  - {error}" in err.getvalue() for error in errors)


def test_dry_run_prints_a_proceed_ruling_and_refuses_a_merge_ruling():
    for rulings, code in ((["proceed R1 — ship it"], None),
                          (["proceed R1 — ship it", "merge P1 — gone"], 2)):
        with tempfile.TemporaryDirectory() as tmp:
            root = dry_run_repo(tmp)
            slice_dir, _ = make_slice(tmp, repo=False)
            ruled_plan(slice_dir, *rulings)
            loop = RunLoop(slice_dir, resume=False)
            loop.repo_root = root
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                try:
                    run_loop.cmd_dry_run(loop)
                except SystemExit as e:
                    assert e.code == code, rulings
                else:
                    assert code is None, rulings
            text = out.getvalue()
            assert ("  ruling  proceed R1  the slice goes on with slice review "
                    "1's findings where that review would ask: ship it") in text
            if code:
                # the per-phase review's ruling went with it (AIWF-290)
                assert "`- merge P1 — gone` is not a driver ruling" in (
                    out.getvalue() + err.getvalue())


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
