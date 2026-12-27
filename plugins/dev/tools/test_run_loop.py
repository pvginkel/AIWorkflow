"""Tests for run_loop — the command: its dry run, which resolves a plan's targets and dispatches
nothing, and what a launch hands the loop that it builds.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_loop.py` or via pytest.
"""

import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_checks  # noqa: E402
import detached_run  # noqa: E402
import kc_environment  # noqa: E402
import plugin_install  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched, run_loop  # noqa: E402
from testkit_git import edit, sh  # noqa: E402
from testkit_loop import call, dry_run_from, dry_run_repo  # noqa: E402
from testkit_phase import gated_specs, specs_as_target, specs_phase  # noqa: E402
from testkit_slice import (  # noqa: E402
    creating_plan,
    kc_lists,
    make_sibling,
    make_slice,
    phase_section,
    rc,
)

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


def committing(rel, text):
    """A step's effect: the session commits `text` as `rel`."""
    return lambda loop: edit(loop.repo_root, rel, text)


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
                    delivery_checks, unread=lambda *a, u=unread: u):
                run_loop.cmd_dry_run(loop)
            assert (f"  unchecked  root={root}  `[delivery]` has no entry for "
                    "it: its push goes out with no check read"
                    in out.getvalue()) is bool(unread)


def test_detach_with_a_dry_run_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        code, _, err = call(run_loop.cmd_run, slice_dir=tmp, resume=False,
                            verbose=False, dry_run=True, detach=True)
        assert code == 2 and "--detach" in err


# -- the grant of the spec repo's push (AIWF-159) -----------------------------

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
