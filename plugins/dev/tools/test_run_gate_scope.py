"""Tests for run_gate_scope.py — the components a phase's gate takes in: those its diff
touches, by the directories they sit in and the paths they name, under any Target.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    ACCEPT_BACKEND_LINT,
    ARCH_YAML,
    BARE_ARGV,
    BARE_LINT_ARGV,
    ROOT_ARGV,
    ROOT_LINT_ARGV,
    TREE,
    KcExitLoop,
    apps_components,
    base_tree,
    dockerimages_components,
    gate_diffs,
    gate_entry,
    linting,
    outputs_of,
    split_components,
    touched_gate_run,
    tree_is,
)
from testkit_loop import TAIL, V, run_to_exit  # noqa: E402
from testkit_phase import moved_base  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    component_argv,
    entries_in_full,
    lint_argv,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
    rc,
    ruled_plan,
)
from testkit_step_lists import still_clock  # noqa: E402

# -- a component Target gates every component its diff touches (AIWF-91) -----
#
# PilotApp's `Target: frontend` phase committed backend code and tests too; the
# gate ran frontend's suite alone, and its reviewer was told GREEN about it.
# The gate now runs each component the phase's diff touches after the
# Target's own, and the reviewer is told which projects the green covers.

def reviewer_prompt(loop):
    return next(p for role, p in loop.prompts
                if role == "code-reviewer").replace("\n", " ")


def test_a_component_gate_runs_every_component_its_diff_touches():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0, 0],
            ["frontend/src/App.tsx", "backend/app/api.py",
             "backend/worker/job.py", "backend/worker/test_job.py"])
        assert code == 0 and not r.script
        # the Target first, then each touched component in manifest order —
        # a file is the deepest component's that holds it, from the phase's
        # own tree
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] == [
            (component_argv("frontend"), repo),
            (component_argv("backend"), repo),
            (component_argv("worker"), repo)]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_cmd"] == "kc project test --project frontend"
        assert ps["gate_projects"] == [gate_entry("frontend", "green"),
                                       gate_entry("backend", "green"),
                                       gate_entry("worker", "green")]
        # one gate run, one history row, one log holding every command
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "gate"] == ["green"]
        log = Path(ps["gate_green_log"]).read_text()
        assert log.index("--project frontend: exit 0") < log.index(
            "=== the phase's diff touches backend: "
            "`kc project test --project backend` ===") \
            < log.index("--project backend: exit 0") \
            < log.index("--project worker: exit 0")
        writer = next(p for role, p in r.prompts
                      if role == "code-writer").replace("\n", " ")
        assert ("the driver gates the phase after you hand back: `kc project "
                "test --project frontend` and `kc project lint --project "
                "frontend`, and both for every other component the phase's "
                "diff touches.") in writer
        narration = (slice_dir / "log.txt").read_text()
        assert ("gate #1 running (kc project test --project frontend, then "
                "kc project lint --project frontend), and for the components "
                "the phase's diff touches: backend, worker") in narration
        assert ("kc project test --project frontend GREEN; kc project test "
                "--project backend GREEN; kc project test --project worker "
                "GREEN)") in narration


def test_a_red_touched_component_fails_the_gate_into_a_fix_round_naming_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            [0, 1, 0, 1, 0, 0], ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1
        gates = [h for h in state["history"] if h["role"] == "gate"]
        assert [h["outcome"] for h in gates] == ["red", "red", "green"]
        # the red component alone measured on the merge base
        assert r.base_runs == [(component_argv("backend"), base_tree(r))]
        # the red row's summary is the red command's, not the Target's
        assert gates[0]["summary"] == "kc project test --project backend: " \
            "exit 1"
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert ("The gate went red on `kc project test --project backend`; "
                "its output is in") in writers[1].replace("\n", " ")
        reviews = [p for role, p in r.prompts if role == "code-reviewer"]
        assert len(reviews) == 1, "the review came after the fix round's green"
    # every touched component runs whatever the Target did, so every red is
    # known to the fix round
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], FIXER_ISSUES, V["exec_done"],
                  V["review_signoff"], *TAIL],
            [1, 1, 1, 1, 0, 0], ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("frontend"), component_argv("backend")] * 3
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert ("The gate went red on `kc project test --project frontend`, "
                "`kc project test --project backend`;") \
            in writers[1].replace("\n", " ")


def test_a_touched_component_with_no_tests_is_named_not_covered_never_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 3],
            ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0 and not r.script, "no fix round was spawned"
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert ps["gate_green_commit"] == r.fake_git.head
        assert ps["gate_projects"] == [gate_entry("frontend", "green"),
                                       gate_entry("backend", "nothing_ran")]
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "gate"] == ["green"]
    # nothing ran anywhere: the gate ran nothing, and says so of every one
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [3, 3, 3, 3],
            ["frontend/src/App.tsx", "backend/app/api.py"])
        assert code == 0 and not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_green_commit"] is None
        assert "frontend, backend defines no tests — proceeding" \
            in (slice_dir / "log.txt").read_text()


def test_a_file_outside_every_component_is_roots():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 3],
            ["frontend/src/App.tsx", "README.md"])
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("frontend"), component_argv("root")]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [gate_entry("frontend", "green"),
                                       gate_entry("root", "nothing_ran")]
    # a manifest that lists no root: nothing gates such a file, and the
    # log says so rather than asking kc for a component it does not have

    def rootless(cwd):
        components = split_components(cwd)
        del components["root"]
        return components

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0],
            ["frontend/src/App.tsx", "README.md"], components=rootless)
        assert code == 0
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("frontend")]
        assert ("the phase's diff touches files no component takes and kc "
                "lists no root — no gate covers them") \
            in (slice_dir / "log.txt").read_text()


# -- a file no deeper component holds is root's and every component's at the
# repo root, but for one that names its paths (AIWF-243) ----------------------
#
# KubeCoder lists `manual` (an MkDocs build) at the repo root beside root: a
# diff to controller/tests/ gated `manual` alone, root's 5133 tests never ran
# and the gate said GREEN. DockerImages lists `architecture` at the repo root
# and no root: `git-sync/architecture.yaml` was git-sync's alone, so
# arch-validate never gated it.

ARCH_SPEC = ":(top,glob)*/architecture.yaml"
ARCH_RC = rc() + ('\n[[component_paths]]\ncomponent = "architecture"\n'
                  'paths = ["*/architecture.yaml"]\n')


def test_the_gate_runs_a_component_for_the_files_its_component_paths_match():
    """Read from the `.aiworkflowrc` in the phase's tree; each honoured
    entry's globs asked of the phase's diff as pathspecs."""
    def matches(answer):
        def setup(r):
            r.fake_git.pathspec_files[ARCH_SPEC] = answer
        return setup

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0],
            [ARCH_YAML, "git-sync/main.go"], target="git-sync",
            components=dockerimages_components, setup=matches(ARCH_YAML),
            config=ARCH_RC)
        assert code == 0 and not r.script
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] == [
            (component_argv("git-sync"), repo),
            (component_argv("architecture"), repo)]
        assert (repo, ("diff", "--name-only", "--no-renames", "base123..HEAD",
                       "--", ARCH_SPEC)) in r.fake_git.calls
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            gate_entry("git-sync", "green"),
            gate_entry("architecture", "green")]
    # a root-level file its paths do not match is no longer architecture's:
    # with no root listed, no gate covers it, and the log says so
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0],
            ["README.md", "git-sync/main.go"], target="git-sync",
            components=dockerimages_components, setup=matches(""),
            config=ARCH_RC)
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("git-sync")]
        assert ("[P1] the phase's diff touches files no component takes and "
                "kc lists no root — no gate covers them") \
            in (slice_dir / "log.txt").read_text()


def test_a_phase_aiworkflowrc_that_does_not_load_gives_its_gate_no_component_paths():
    """Never a bail: the gate goes on as though the file named none, and
    the log says why, with the error's first line."""
    broken = ARCH_RC + ('\n[[component_paths]]\ncomponent = "root"\n'
                        'paths = ["*.md"]\n')

    def breaks(loop):
        (loop.repo_root / ".aiworkflowrc").write_text(broken)

    def mends(loop):
        # at the phase's stamp, mended before Refactoring reads the file
        stamp = loop._stamp_done

        def stamp_and_mend(phase_id):
            stamp(phase_id)
            (loop.repo_root / ".aiworkflowrc").write_text(ARCH_RC)
        loop._stamp_done = stamp_and_mend

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [(*V["exec_done"], breaks), V["review_signoff"], *TAIL],
            [0], [ARCH_YAML], target="git-sync",
            components=dockerimages_components, config=ARCH_RC, setup=mends)
        assert code == 0 and not r.script
        # git-sync holds the file, and architecture, naming no paths now, is
        # not gated for a file a deeper component holds
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("git-sync")]
        assert not any("--" in args and ARCH_SPEC in args
                       for _, args in r.fake_git.calls)
        assert ("[P1] the .aiworkflowrc in the gate's tree does not load, so "
                "the gate takes no `[[component_paths]]`: `[[component_paths]]` "
                f"2 in {repo / '.aiworkflowrc'} names `root`") \
            in (slice_dir / "log.txt").read_text()


def test_a_gate_ruling_waives_a_touched_component_unrun():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0],
            ["frontend/src/App.tsx", "backend/app/api.py"],
            rulings=["gate backend — Jenkins validation build — suites need "
                     "Postgres"])
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("frontend")]
        state = load_state(slice_dir)
        ps = state["phases"]["1"]
        assert ps["gate_projects"] == [gate_entry("frontend", "green"),
                                       gate_entry("backend", "waived")]
        narration = (slice_dir / "log.txt").read_text()
        assert ("test gate for backend (the phase's diff touches it) waived "
                "by plan.md's `## Driver rulings` (substitute: Jenkins "
                "validation build) — not run") in narration
        assert "Gate waived by ruling: backend — Jenkins validation build" \
            in entries_in_full(slice_dir)
        assert state["rulings_reported"] == ["gate backend"]


def test_a_waived_target_runs_none_of_the_components_its_diff_touches():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [1] * 4,
            ["frontend/src/App.tsx", "backend/app/api.py"],
            rulings=["gate frontend — Jenkins validation build — suites "
                     "need Postgres"])
        assert code == 0 and not r.script
        assert r.phase_gate_runs == [] and gate_diffs(r) == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] is None


def test_a_whole_repo_target_gates_no_touched_component():
    """A repo path (or a GitHub clone) gates the repo whole: bare `kc
    project test`, every component once. `root` is a component, and gates
    the components its diff touches (AIWF-154)."""
    touched = ["frontend/src/App.tsx", "backend/app/api.py"]
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0], touched,
            target="../Sibling")
        assert code == 0
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] == [
            (BARE_ARGV, sib)]
        assert [(argv, cwd) for argv, cwd, _ in r.phase_lint_runs] == [
            (BARE_LINT_ARGV, sib)]
        assert gate_diffs(r) == []
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            {"project": "../Sibling", "cmd": "kc project test",
             "outcome": "green",
             "lint": {"cmd": "kc project lint", "outcome": "nothing_ran"}}]
        assert "It covers" not in reviewer_prompt(r)


# -- `Target: root` gates the components its diff touches too (AIWF-154) -------
#
# A KubeCoder root phase made a Go change under worker/ and gated green on
# root's own suite alone: root's own statement is the manifest's for root, not
# the repo whole. Where root declares no tests, every component's run, touched
# or not; where its lint fell back to the bare command, that ran every
# component's already, so a touched component's is not run again.

ROOT_TOUCHED = ["frontend/src/App.tsx", "backend/app/api.py"]


def root_entry(test=None, test_outcome="green", lint=None,
               lint_outcome="green"):
    """Root's `gate_projects` entry: the command each verb's outcome stands
    on — root's own unless given (the bare one after a fallback)."""
    return {"project": "root", "cmd": " ".join(test or ROOT_ARGV),
            "outcome": test_outcome,
            "lint": {"cmd": " ".join(lint or ROOT_LINT_ARGV),
                     "outcome": lint_outcome}}


def test_a_root_target_gates_the_components_its_diff_touches():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 0, 0],
            ROOT_TOUCHED, target="root", setup=linting(0, 0, 0))
        assert code == 0 and not r.script
        # root's own test and lint first, then each touched component's
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_order] == [
            (ROOT_ARGV, repo), (ROOT_LINT_ARGV, repo),
            (component_argv("frontend"), repo), (lint_argv("frontend"), repo),
            (component_argv("backend"), repo), (lint_argv("backend"), repo)]
        assert gate_diffs(r)
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_cmd"] == " ".join(ROOT_ARGV)
        assert ps["gate_projects"] == [root_entry(),
                                       gate_entry("frontend", "green", "green"),
                                       gate_entry("backend", "green", "green")]
        assert ("gate #1 running (kc project test --project root, then kc "
                "project lint --project root), and for the components the "
                "phase's diff touches: frontend, backend") \
            in (slice_dir / "log.txt").read_text()
    # a manifest that lists root alone: nothing else to touch, root's own is
    # the gate
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0],
            ROOT_TOUCHED, target="root",
            components=lambda cwd: {"root": Path(cwd)})
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [ROOT_ARGV]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            root_entry(lint=BARE_LINT_ARGV, lint_outcome="nothing_ran")]


@still_clock
def test_a_root_with_no_tests_gates_every_component_touched_or_not():
    script = [V["exec_done"], V["review_signoff"], *TAIL]
    tests = [component_argv(c) for c in ("frontend", "backend", "worker")]
    empty = root_entry(test_outcome="nothing_ran")
    worker = {"project": "worker", "cmd": " ".join(tests[2]),
              "outcome": "green"}
    # every component's test runs; the lint beside it for a touched one alone,
    # since root has a lint of its own
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [3, 0, 0, 0], ROOT_TOUCHED, target="root",
            setup=linting(0, 0, 0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, tests[0], lint_argv("frontend"),
            tests[1], lint_argv("backend"), tests[2]]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [
            empty, gate_entry("frontend", "green", "green"),
            gate_entry("backend", "green", "green"), worker]
        assert ("(0s, kc project test --project root nothing ran; kc project "
                "lint --project root GREEN; kc project test --project "
                "frontend GREEN; kc project lint --project frontend GREEN; kc "
                "project test --project backend GREEN; kc project lint "
                "--project backend GREEN; kc project test --project worker "
                "GREEN)") in (slice_dir / "log.txt").read_text()
    # root's lint went bare and ran every component's: covered, not run again
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [3, 0, 0, 0], ROOT_TOUCHED, target="root",
            setup=linting(3, 0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, BARE_LINT_ARGV, *tests]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [
            root_entry(test_outcome="nothing_ran", lint=BARE_LINT_ARGV),
            *(gate_entry(c, "green", "covered")
              for c in ("frontend", "backend", "worker"))]
        assert ("=== `kc project lint --project backend` not run — the bare "
                "`kc project lint` above ran every component ===") \
            in Path(ps["gate_green_log"]).read_text()
        assert ("[P1] `kc project lint --project backend` not run — root's "
                "gate fell back to the bare `kc project lint`, which ran "
                "every component") in (slice_dir / "log.txt").read_text()
    # so it is where root has tests of its own
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [0, 0, 0], ROOT_TOUCHED, target="root",
            setup=linting(3, 0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, BARE_LINT_ARGV, *tests[:2]]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            root_entry(lint=BARE_LINT_ARGV),
            gate_entry("frontend", "green", "covered"),
            gate_entry("backend", "green", "covered")]
    # none of them has a test either: the repo defines none
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [3] * 8, ROOT_TOUCHED, target="root")
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            ROOT_ARGV, *tests] * 2
        ps = load_state(slice_dir)["phases"]["1"]
        assert [p["outcome"] for p in ps["gate_projects"]] == [
            "nothing_ran"] * 4
        assert ps["gate_green_commit"] is None
        assert "the repo defines no tests — proceeding" \
            in (slice_dir / "log.txt").read_text()
    # an accept ruling kept the bare lint from running: nothing ran every
    # component's lint, so the touched ones are linted under their own rulings
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [3, 0, 0, 0], ROOT_TOUCHED, target="root",
            rulings=[ACCEPT_BACKEND_LINT], setup=linting(3, 0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, tests[0], lint_argv("frontend"),
            *tests[1:]]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            root_entry(test_outcome="nothing_ran", lint=BARE_LINT_ARGV,
                       lint_outcome="accepted"),
            gate_entry("frontend", "green", "green"),
            gate_entry("backend", "green", "accepted"), worker]
    # a component whose gate a ruling waives is not run with the others
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, script, [3, 0, 0], ROOT_TOUCHED, target="root",
            rulings=["gate worker — Jenkins validation build — suites need "
                     "Postgres"], setup=linting(0, 0, 0))
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            ROOT_ARGV, *tests[:2]]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"][-1] \
            == gate_entry("worker", "waived")
        assert ("[P1] test gate for worker (root declares none of its own) "
                "waived by plan.md's `## Driver rulings`") \
            in (slice_dir / "log.txt").read_text()


# -- a repository of several apps -----------------------------------------------
#
# A component's name says its app. A file of an app that is in none of its
# components is every one's of that app, and what `root` declares none of it
# hands to the root app's other components, never to another app's.

ROOT_LINT = root_entry(lint_outcome="nothing_ran")
SIGNED = [V["exec_done"], V["review_signoff"], *TAIL]


def test_a_file_of_an_app_outside_its_components_gates_every_one_of_the_app():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, SIGNED, [0] * 3, ["apps/core/libs/chat.py"],
            target="core:backend", components=apps_components,
            setup=linting(0, 0))
        assert code == 0 and not r.script
        # not root's any longer, and no other app's
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            component_argv("core:backend"), lint_argv("core:backend"),
            component_argv("core:frontend"), lint_argv("core:frontend")]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            gate_entry("core:backend", "green", "green"),
            gate_entry("core:frontend", "green", "green")]
    # one in a component is that component's, another group's in the app's
    # folder too, and one in no app's folder is root's
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, SIGNED, [0] * 3,
            ["apps/core/docs/page.md", "apps/dependencies.toml"],
            target="core:backend", components=apps_components)
        assert code == 0 and not r.script
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv(c) for c in ("core:backend", "root", "docs:core")]


@still_clock
def test_a_root_with_no_tests_hands_them_to_the_root_apps_others_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, SIGNED, [3, 0, 0],
            ["Jenkinsfile", "apps/core/backend/api.py"], target="root",
            components=apps_components, setup=linting(0, 0))
        assert code == 0 and not r.script
        # the library's test, and what the diff touches of another app
        assert [argv for argv, _, _ in r.phase_gate_order] == [
            ROOT_ARGV, ROOT_LINT_ARGV, component_argv("pilot-ui"),
            component_argv("core:backend"), lint_argv("core:backend")]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"] == [
            root_entry(test_outcome="nothing_ran"),
            {"project": "pilot-ui", "cmd": " ".join(component_argv("pilot-ui")),
             "outcome": "green"},
            gate_entry("core:backend", "green", "green")]
        said = (slice_dir / "log.txt").read_text()
        assert ("root declares no tests, so the gate runs those of the root "
                "app's other components, each a command of its own: "
                "pilot-ui\n") in said
        gate_log = (outputs_of(r) / "gate_r1.log").read_text()
        assert ("=== root declares no tests: `kc project test --project "
                "pilot-ui` ===") in gate_log
        assert ("=== the phase's diff touches core:backend: `kc project test "
                "--project core:backend` ===") in gate_log
    # none has a test: the repository may well have some
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, SIGNED, [3] * 4, ["Jenkinsfile"], target="root",
            components=apps_components, setup=linting(0, 0))
        assert code == 0 and not r.script
        assert load_state(slice_dir)["phases"]["1"]["gate_green_commit"] is None
        assert ("[P1] root, pilot-ui defines no tests — proceeding "
                "unverified") in (slice_dir / "log.txt").read_text()


def root_gate(r, repo, touched, rcs, lints, pid="1"):
    """One gate of a `Target: root` in a repo of several apps, the driver's own
    over scripted exits: (whether it passed, the commands it ran)."""
    r.fake_git.diff_files = "\n".join(touched)
    r.gate_rcs, r.lint_rcs = list(rcs), list(lints)
    ps = r._phase_state(pid)
    outputs_of(r).mkdir(parents=True, exist_ok=True)
    before = len(r.phase_gate_order)
    with patched(kc_environment, load_project_dirs=apps_components):
        r.project_dirs = apps_components(repo)
        passed, _ = r._run_gate(
            pid, ps, outputs_of(r), r._resolve_target("root"), "base123",
            rerun=r._rerun_of(pid, ps) if before else None)
    return passed, [argv for argv, _, _ in r.phase_gate_order[before:]]


def test_a_root_with_no_lint_hands_it_to_the_root_apps_others_alone():
    ui, ui_lint = component_argv("pilot-ui"), lint_argv("pilot-ui")

    def gated(touched, rcs, lints, rulings=()):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First", "root")])
            if rulings:
                ruled_plan(slice_dir, *rulings,
                           body=phase_section("1", "First", "root"))
            r = KcExitLoop(slice_dir, [], repo_root=repo)
            r.state = {"phases": {}, "history": []}
            passed, ran = root_gate(r, repo, touched, rcs, lints)
            return (passed, ran, r.state["phases"]["1"]["gate_projects"],
                    (slice_dir / "log.txt").read_text())

    # the library is there for its lint alone, beside root's own
    passed, ran, projects, said = gated(["Jenkinsfile"], [0], [3, 0])
    assert passed and ran == [ROOT_ARGV, ROOT_LINT_ARGV, ui_lint]
    lints = [{"cmd": " ".join(ui_lint), "outcome": "green"}]
    assert projects == [{**ROOT_LINT, "lints": lints}]
    assert ("root declares no lint, so the gate runs those of the root app's "
            "other components, each a command of its own: pilot-ui\n") in said
    assert "kc project lint --project pilot-ui GREEN" in said
    # where the gate tests it, its lint is beside that test
    passed, ran, projects, _ = gated(
        ["libs/pilot-ui/index.ts", "apps/core/backend/api.py"], [0, 0, 0],
        [3, 0, 0])
    assert passed and ran == [ROOT_ARGV, ROOT_LINT_ARGV, ui, ui_lint,
                              component_argv("core:backend"),
                              lint_argv("core:backend")]
    assert projects == [ROOT_LINT, gate_entry("pilot-ui", "green", "green"),
                        gate_entry("core:backend", "green", "green")]
    # and so it is where root declares no tests either
    passed, ran, projects, _ = gated(["Jenkinsfile"], [3, 0], [3, 0])
    assert passed and ran == [ROOT_ARGV, ROOT_LINT_ARGV, ui, ui_lint]
    assert projects[1:] == [gate_entry("pilot-ui", "green", "green")]
    # a red one is the gate's red
    passed, _, projects, _ = gated(["Jenkinsfile"], [0], [3, 1])
    assert not passed and projects[0]["lints"][0]["outcome"] == "red"
    # one that has none to run is not, and makes no gate green
    passed, _, projects, said = gated(["Jenkinsfile"], [0], [3, 3])
    assert passed and projects[0]["lints"][0]["outcome"] == "nothing_ran"
    assert "pilot-ui nothing ran" not in said
    # a ruling on the component holds for it
    for ruling, outcome, words in (
            ("accept pilot-ui lint — red before this slice", "accepted",
             "accepts its red (red before this slice)"),
            ("gate pilot-ui — the next build — needs a browser", "waived",
             "[P1] lint gate for pilot-ui (root declares none of its own) "
             "waived by plan.md's `## Driver rulings`")):
        passed, ran, projects, said = gated(["Jenkinsfile"], [0], [3],
                                            [ruling])
        assert passed and ran == [ROOT_ARGV, ROOT_LINT_ARGV]
        assert projects[0]["lints"] == [
            {"cmd": " ".join(ui_lint), "outcome": outcome}]
        assert words in said


def test_a_red_lint_handed_on_by_root_is_run_again_alone():
    """It is a command of the gate like another: named to who fixes it, and
    the one that runs again on the same tree."""
    with tempfile.TemporaryDirectory() as tmp, tree_is(TREE):
        slice_dir, repo = make_slice(tmp, phases=[("1", "First", "root")])
        r = KcExitLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {}, "history": []}
        passed, _ = root_gate(r, repo, ["Jenkinsfile"], [0], [3, 1])
        assert not passed and r._red_cmds(
            r.state["phases"]["1"], r._resolve_target("root")) \
            == f"`{' '.join(lint_argv('pilot-ui'))}`"
        passed, ran = root_gate(r, repo, ["Jenkinsfile"], [], [0])
        assert passed and ran == [lint_argv("pilot-ui")]
        # and its green stands for the next gate
        passed, ran = root_gate(r, repo, ["Jenkinsfile"], [], [])
        assert passed and ran == []


def test_the_gate_takes_its_components_from_the_reviews_merge_base():
    """The diff the gate reads its components from is the phase's range from
    its merge base — and, after a rebase onto a moved base, the range as the
    rebase re-took it, which the merge's re-gate reads."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r, code = touched_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [],
            ["frontend/src/App.tsx", "backend/app/api.py"],
            setup=lambda loop: (
                moved_base(loop, "2"),
                setattr(loop.fake_git, "merge_base", "mb-before"),
                setattr(loop.fake_git, "rebased_merge_base", "mb-after")))
        assert code == 0 and not r.script
        assert [c[-1] for c in gate_diffs(r)] == ["mb-before..HEAD",
                                                 "mb-after..HEAD"]
        # both the first gate and the merge's re-gate took backend in
        assert [argv for argv, _, _ in r.phase_gate_runs] == [
            component_argv("frontend"), component_argv("backend")] * 2
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["landed"]["base"] == "mb-after"
        assert ps["gate_green_commit"] == "new222"
        # the driver's own rebase narrates itself, never as a writer's move
        assert "merge base moved" not in (slice_dir / "log.txt").read_text()


def test_a_shared_sibling_components_gate_takes_touched_components_in_its_worktree():
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp, name="Shared")

        def lists(cwd):
            cwd = Path(cwd)
            return (split_components(cwd) if cwd.name != "repo"
                    else {PROJECT: cwd})

        slice_dir, repo = make_slice(tmp, phases=[("1", "Web", "frontend")])
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo)
        r.fake_git.diff_files = "frontend/src/App.tsx\nbackend/app/api.py"
        work = r.worktree_root / "Shared" / "074-P1"
        with patched(kc_environment, load_project_dirs=lists,
                     shared_repo_dirs=lambda: {sib.resolve()}):
            assert run_to_exit(r) == 0
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] == [
            (component_argv("frontend"), work),
            (component_argv("backend"), work)]
        assert [root for root, c in r.fake_git.calls
                if c[:3] == ("diff", "--name-only", "--no-renames")
                and c[-1].endswith("..HEAD")] == [work]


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
