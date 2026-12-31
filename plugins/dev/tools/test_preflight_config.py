"""Tests for preflight_config, the checks on `.aiworkflowrc`: the optional phases' pointers, the
devlock's lease, what `[migrations]`, `[[component_paths]]` and `[[delivery.repos]]` name, and the
command of `[apps]`.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_config.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight  # noqa: E402
import preflight_answer  # noqa: E402
import preflight_config  # noqa: E402
import preflight_kc  # noqa: E402
import project_config  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    APP,
    _checkout,
    a_config,
    cloning_main,
    declared,
    failure_of,
    refused,
)
from testkit_project_command import a_folder  # noqa: E402

# -- optional phases ---------------------------------------------------------

def test_a_switched_off_phase_is_not_gated_on_a_procedure_doc():
    """The point of the switch: a project that runs no doc phase must not be
    made to name the doc it would have executed."""
    preflight_config.check_phase_pointers(
        a_config(test_phase=False, doc_phase=False))


def test_a_phase_that_does_run_still_needs_its_doc():
    """Switching the *other* phase off changes nothing for this one — the
    forgotten-pointer signal survives the phases becoming optional."""
    code, message = refused(preflight_config.check_phase_pointers,
                            a_config(doc_phase=False))
    assert code == 1 and "test_phase.strategy" in message
    code, message = refused(preflight_config.check_phase_pointers,
                            a_config(test_phase=False))
    assert code == 1 and "doc_phase.plan" in message


def test_an_unnamed_lease_is_checked_for_nothing():
    preflight_config.check_devlock(a_config())


def test_a_lease_with_nowhere_to_live_bails():
    """A typo'd lease path would take a lock nothing else contends for —
    coordinating nothing, and looking exactly like coordination."""
    code, message = refused(
        preflight_config.check_devlock,
        a_config(devlock_lease=Path("/nonexistent/scripts/.devlock.lock")))
    assert code == 1 and "devlock.lease" in message


def test_origin_taken_with_no_migrations_named_is_one_warning_and_no_refusal():
    """The run loop knows a migration by `[migrations]` alone. Said only where
    the loop takes origin and the table is missing, with a lease or without,
    and by the lease's check, which the run profile alone runs."""
    with tempfile.TemporaryDirectory() as tmp:
        leased = {"devlock_lease": Path(tmp) / ".devlock.lock"}
        named = {"migration_paths": ("db/*.py",), "migration_check": "true"}
        for lease in (leased, {}):
            for over, said in (({"take_origin": True}, True),
                               ({"take_origin": True, **named}, False),
                               ({"test_phase": False}, True),
                               ({"test_phase": False, **named}, False),
                               ({"test_phase": False, "push": False}, False),
                               ({}, False), (named, False)):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    preflight_config.check_devlock(a_config(**lease, **over))
                assert out.getvalue() == (
                    "warning: /repo/.aiworkflowrc has no `[migrations]` "
                    "table, so the run loop, which takes a moved origin in "
                    "before it pushes, takes it whatever migrations both "
                    "sides carry\n" if said else ""), (lease, over)
    assert [p for p, checks in preflight.PROFILES.items()
            if "devlock" in checks] == ["run"]


def test_no_migrations_table_is_checked_for_nothing():
    preflight_config.check_migrations(Path("/nonexistent"), a_config())


def test_each_migration_glob_must_match_a_tracked_file():
    """A typo'd glob is a migration check no phase ever runs. Matched as
    git pathspecs from the repo root: `*` stays within a directory, so
    `versions/*.py` does not reach a file one level down."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "backend" / "versions" / "old").mkdir(parents=True)
        (root / "backend" / "versions" / "0001_init.py").write_text("")
        (root / "backend" / "versions" / "old" / "0000.sql").write_text("")
        (root / "untracked.py").write_text("")
        for args in (["init", "-q"], ["add", "backend"]):
            subprocess.run(["git", "-C", str(root), *args], check=True)
        preflight_config.check_migrations(root, a_config(
            migration_paths=("backend/versions/*.py", "backend/**/*.sql"),
            migration_check="true"))
        for glob in ("backend/versions/*.sql", "*.py", "untracked.py"):
            code, message = refused(
                preflight_config.check_migrations, root,
                a_config(migration_paths=("backend/versions/*.py", glob),
                         migration_check="true"))
            assert code == 1, glob
            assert f"`{glob}` in `migrations.paths`" in message, message
            assert "matches no file" in message


def test_run_checks_the_migration_globs_and_plan_and_triage_do_not():
    assert "migrations" in preflight.PROFILES["run"]
    assert "migrations" not in preflight.PROFILES["plan"]
    assert "migrations" not in preflight.PROFILES["triage"]


# -- component paths (AIWF-243) ------------------------------------------------

class kc_lists:
    """Stands in for the `subprocess` module: `kc project list
    --output=json` answers these {name: cwd} components, every other
    command — git — runs for real."""

    def __init__(self, components):
        self.stdout = json.dumps([{"name": name, "cwd": str(cwd),
                                   "description": ""}
                                  for name, cwd in components.items()])
        self.calls = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        if argv[:3] == ["kc", "project", "list"]:
            return subprocess.CompletedProcess(argv, 0, self.stdout, "")
        return subprocess.run(argv, **kwargs)


def a_component_paths_repo(tmp):
    """A git repo tracking `git-sync/architecture.yaml` and
    `backup-server/architecture.yaml`, `untracked.yaml` beside them; and
    kc's list for it, `architecture` at the repo root."""
    root = Path(tmp).resolve()
    for name in ("git-sync", "backup-server"):
        (root / name).mkdir()
        (root / name / "architecture.yaml").write_text("")
    (root / "untracked.yaml").write_text("")
    for args in (["init", "-q"], ["add", "git-sync", "backup-server"]):
        subprocess.run(["git", "-C", str(root), *args], check=True)
    return root, {"architecture": root, "git-sync": root / "git-sync",
                  "backup-server": root / "backup-server"}


def component_paths(*entries):
    return a_config(component_paths=tuple(
        (name, tuple(globs)) for name, globs in entries))


def test_no_component_paths_are_checked_for_nothing():
    """kc is not even asked: a cwd that does not exist would fail it."""
    preflight_config.check_component_paths(Path("/nonexistent"), a_config())


def test_each_component_paths_entry_names_a_component_at_the_repo_root_whose_globs_match():
    """The gate honours an entry only for a component kc lists at the repo
    root, and a typo'd glob is a gate that never fires."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root, listed = a_component_paths_repo(tmp)
        with patched(preflight_kc, subprocess=kc_lists(listed)):
            preflight_config.check_component_paths(root, component_paths(
                ("architecture", ["*/architecture.yaml",
                                  "git-sync/architecture.yaml"])))
            code, message = refused(
                preflight_config.check_component_paths, root,
                component_paths(("arch", ["*/architecture.yaml"])))
            assert code == 1
            assert "names `arch`, which `kc project list` does not list" \
                in message
            code, message = refused(
                preflight_config.check_component_paths, root,
                component_paths(("git-sync", ["*/architecture.yaml"])))
            assert code == 1
            assert (f"names `git-sync`, whose cwd is {root / 'git-sync'}, "
                    f"not the repo root {root}") in message
            for glob in ("*.yaml", "untracked.yaml", "**/arch.yaml"):
                code, message = refused(
                    preflight_config.check_component_paths, root,
                    component_paths(("architecture",
                                     ["*/architecture.yaml", glob])))
                assert code == 1, glob
                assert (f"`{glob}` in the `paths` of `architecture` in "
                        "`[[component_paths]]`") in message, message
                assert "matches no file" in message
                assert str(preflight_answer.CONTRACT_DOC) in message


def test_a_failed_component_paths_check_names_its_check():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root, listed = a_component_paths_repo(tmp)
        with patched(preflight_kc, subprocess=kc_lists(listed)), \
                contextlib.redirect_stderr(io.StringIO()):
            try:
                preflight_config.check_component_paths(
                    root, component_paths(("arch", ["*/architecture.yaml"])))
            except preflight_answer.Failure as failure:
                assert failure.check == "component_paths"
            else:
                raise AssertionError("an unlisted component passed")


def test_run_checks_the_component_paths_after_the_migrations_and_plan_and_triage_do_not():
    run = preflight.PROFILES["run"]
    assert run.index("component_paths") == run.index("migrations") + 1
    assert "component_paths" not in preflight.PROFILES["plan"]
    assert "component_paths" not in preflight.PROFILES["triage"]
    cfg = component_paths(("architecture", ["*/architecture.yaml"]))
    seen = []
    for profile in ("triage", "plan", "run"):
        seen.clear()
        with patched(preflight_config, check_component_paths=lambda root, c:
                     seen.append(c)):
            code, _ = cloning_main(profile, APP, cfg, None, declared())
        assert code is None, profile
        assert seen == ([cfg] if profile == "run" else []), profile


# -- delivery (AIWF-346) -------------------------------------------------------

def delivery(*roots, **commands):
    """A config whose `[delivery]` gives each of `roots` these commands."""
    commands = commands or {"follow": "follow-build"}
    return a_config(delivery=tuple(
        project_config.RepoDelivery(root, **commands)
        for root in roots))


def test_no_delivery_table_and_the_primarys_own_commands_are_checked_for_nothing():
    """The primary repo is the one preflight runs in, so its entry is not
    looked for: `/repo` does not exist."""
    preflight_config.check_delivery(a_config())
    preflight_config.check_delivery(delivery(Path("/repo")))


def test_each_delivery_repo_must_be_the_root_of_a_git_checkout():
    """A worktree's `.git` is a file, and a checkout. A folder that is none,
    one inside a checkout and one that does not exist are typos."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        sib = _checkout(work / "Sib")
        (sib / "scripts").mkdir()
        (work / "Linked").mkdir()
        (work / "Linked" / ".git").write_text("gitdir: /elsewhere\n")
        (work / "Plain").mkdir()
        preflight_config.check_delivery(delivery(sib, work / "Linked"))
        for wrong in (work / "Plain", sib / "scripts", work / "Gone"):
            code, message = refused(preflight_config.check_delivery,
                                    delivery(sib, wrong))
            assert code == 1, wrong
            assert (f"`[[delivery.repos]]` in /repo/.aiworkflowrc names "
                    f"{wrong}, which is not a git checkout") in message
            assert "Correct its `path`" in message
            assert str(preflight_answer.CONTRACT_DOC) in message
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                preflight_config.check_delivery(delivery(work / "Gone"))
            except preflight_answer.Failure as failure:
                assert failure.check == "delivery"
            else:
                raise AssertionError("a repo that is not there passed")


def test_run_checks_the_delivery_repos_and_plan_and_triage_do_not():
    cfg = delivery(Path("/nonexistent/Sib"))
    for profile in ("triage", "plan", "run"):
        code, message = cloning_main(profile, APP, cfg, None, declared())
        assert code == (1 if profile == "run" else None), profile
        assert ("/nonexistent/Sib" in message) is (profile == "run"), profile


# -- what each app uses --------------------------------------------------------

def an_app_repo(folder, command):
    """A git repo that tracks `libs/ui/index.ts`, whose `.aiworkflowrc` names
    `command`, or no command where it is None."""
    (folder / "libs" / "ui").mkdir(parents=True)
    (folder / "libs" / "ui" / "index.ts").write_text("")
    (folder / ".aiworkflowrc").write_text(
        f"[apps]\nlibraries = {json.dumps(command)}\n" if command else "")
    for args in (["init", "-q"], ["add", "."]):
        subprocess.run(["git", "-C", str(folder), *args], check=True)
    return folder


def test_what_each_app_uses_is_asked_once_and_an_answer_passes():
    for command, asked in (
            (None, ""), ("""echo asked >>asked; echo '{"core": ["libs/ui"]}'""",
                         "asked\n")):
        with a_folder() as folder:
            root = an_app_repo(folder, command)
            preflight_config.check_apps(root)
            seen = root / "asked"
            assert (seen.read_text() if seen.exists() else "") == asked


def test_a_command_with_no_usable_answer_is_refused_with_what_it_said():
    for command, why, said in (
            ("echo checking; echo no lockfile >&2; exit 4",
             "exited 4: no lockfile", "checking\nno lockfile"),
            ("""echo '{"core": ["libs/iu"]}'""",
             "names `libs/iu` for core, and git tracks no such file or folder",
             '{"core": ["libs/iu"]}')):
        with a_folder() as folder:
            failure = failure_of(preflight_config.check_apps,
                                 an_app_repo(folder, command))
        assert (failure.code, failure.check) == (1, "apps")
        assert failure.fact == (
            f"Nobody can tell what the apps of {folder} use, so a run would "
            f"spare none of them: the command of `[apps] libraries` {why}.")
        assert "or delete the key" in failure.fix
        assert str(preflight_answer.CONTRACT_DOC) in failure.fix
        assert failure.output == said


def test_run_asks_what_each_app_uses_after_the_sync_and_plan_and_triage_do_not():
    """The tree and its file as the pull left them."""
    run = preflight.PROFILES["run"]
    assert run.index("synced") < run.index("apps") < run.index("baseline_build")
    for profile in ("triage", "plan", "run"):
        with a_folder() as folder:
            code, message = cloning_main(
                profile, an_app_repo(folder, "exit 9"), a_config(), None,
                declared())
        assert code == (1 if profile == "run" else None), profile
        assert ("exited 9" in message) is (profile == "run"), profile


def test_a_phase_gate_table_off_its_shape_fails_the_config_check():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / ".aiworkflowrc").write_text(
            '[phase_gate]\nselection = "yes"\n')
        code, message = refused(preflight_config.load_config, Path(tmp))
    assert code == 1
    assert "`phase_gate.selection`" in message
    assert "must be true or false (got 'yes')" in message


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
