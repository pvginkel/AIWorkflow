"""Tests for run_dispatch.py: what the dispatches of a phase carry beside their prompt.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import plan_phases  # noqa: E402
import plugin_install  # noqa: E402
from run_prompts import (  # noqa: E402
    EXECUTOR_GATE_FIX_PROMPT,
    EXECUTOR_PROMPT,
    EXECUTOR_REVIEW_FIX_PROMPT,
)
from tail_prompts import FIXES_PROMPT, TEST_PHASE_PROMPT, WRAP_UP_PROMPT  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIXES_DONE,
    FixesLoop,
    fix_in,
    fixes_to_exit,
    fixes_world,
    ruled_fix,
)
from testkit_gate import (  # noqa: E402
    apps_components,
    fixer_prompt,
    root_components,
    spec_gate_run,
)
from testkit_git import plain_git  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SELECTING_RC  # noqa: E402
from testkit_phase import spec_check_hint  # noqa: E402
from testkit_plugin_install import skill_md, skills_installed  # noqa: E402
from testkit_script import (  # noqa: E402
    FIXER_FIXES,
    FIXER_ISSUES,
    VERDICT_TAIL,
    fixer_commits,
    mends,
)
from testkit_slice import (  # noqa: E402
    flat,
    make_sibling,
    make_slice,
    phase_section,
    plant_waiting,
    rc,
    reviews_of,
    sibling_phase_slice,
)
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402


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
        assert ("[P2] digest: P1's done-record has no 'Later phases:' list "
                "— carried whole") in (slice_dir / "log.txt").read_text()
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "**Done (P1).** Laid; no block behind it." in prompt


def test_phase_digest_logs_a_label_with_no_list_behind_it():
    """AIWF-445: such a record counted as summarised, so its bare label rode
    the digest and the log said nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            phase_section("1", "Groundwork", done=True,
                          body="**Done (P1).** Laid.\n\nLater phases:\n\n"
                               "The seam is `x.py`.\n"),
            phase_section("1a", "More", done=True,
                          body="**Done (P1a).** Laid.\n\nLater phases:\n\n"
                               "- call `y.py`.\n\nIts story.\n"),
            ("2", "The feature"),
        ])
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert ("[P2] digest: P1's done-record has no 'Later phases:' list "
                "— carried whole") in log
        assert "P1a's done-record" not in log
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "The seam is `x.py`." in prompt
        assert "Later phases:\n- call `y.py`." in prompt
        assert "Its story." not in prompt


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


def test_roots_gate_hint_names_the_root_apps_components_among_several_apps():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = apps_components(repo)
        with patched(kc_environment, load_project_dirs=apps_components):
            assert r._gate_hint(r._resolve_target("root"), "base123") == (
                ": `kc project test --project root`, and those of the root "
                "app's other components, the ones with no colon in their "
                "names or `root` before it, `--project <c>`, when that runs "
                "nothing (exit 3); `kc project lint --project root`, and "
                "theirs in the same way when that runs nothing; and both, "
                "`--project <c>`, for every other component the phase's diff "
                f"touches. {gate_commands.NOTHING_RAN_HINT}")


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
        for template in (EXECUTOR_PROMPT,
                         EXECUTOR_GATE_FIX_PROMPT,
                         EXECUTOR_REVIEW_FIX_PROMPT,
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

    for template in (FIXES_PROMPT, TEST_PHASE_PROMPT,
                     WRAP_UP_PROMPT):
        assert template.count("{philosophy_line}") == 1
        said = template.format_map(Bare(philosophy_line=""))
        assert "\n\n\n" not in said and "philosophy" not in said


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
