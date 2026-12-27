"""Tests for run_targets — a Target in this repo or a sibling, one a phase has still to
create, and one that is not cloned.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_targets.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_driver import PROJECT, Bailout, RunLoop, patched, run_loop  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    ScriptedLoop,
    V,
    dry_run_from,
    dry_run_repo,
    run_to_exit,
)
from testkit_slice import (  # noqa: E402
    adds_manifest,
    creating_plan,
    kc_lists,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
)

# -- components a phase creates -----------------------------------------------
#
# A phase may register a NEW `kc project list` component (slice 181 stood up a
# second Node project). The run's opening snapshot of the component set would
# call that name invalid for the whole run, so the set is re-read at every plan
# load and a `Creates:` declaration covers the window before the phase runs.

def test_self_creating_phase_resolves_optimistically():
    """The executor registers the component mid-phase and the gate runs
    after, so the argv is right by the time it is used."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = {PROJECT: Path(repo)}
        target = r._resolve_target("newcomp", creates=["root", "newcomp"])
        assert target.kind == "project"
        assert target.gate_argv == ["kc", "project", "test",
                                    "--project", "newcomp"]
        assert target.git_root == Path(repo) and target.gate_cwd == Path(repo)
        for kwargs in ({}, {"creates": ["othercomp"]}):
            try:
                r._resolve_target("newcomp", **kwargs)
            except ValueError as e:
                assert "neither a `kc project list` component" in str(e)
            else:
                raise AssertionError(
                    f"undeclared unknown target must raise ({kwargs})")


def test_target_errors_wait_for_the_phase_that_creates_the_component():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = {PROJECT: Path(repo)}

        def errors_for(*sections):
            phases, structure = parse_plan(creating_plan(*sections))
            assert structure == []
            return r._plan_targets(phases)[1]

        # an earlier pending phase declares it — expected, not wrong
        assert errors_for(
            phase_section("1", "Stand it up", PROJECT,
                          body="Creates: newcomp\n"),
            phase_section("2", "Use it", "newcomp")) == []
        # the phase creates its own target
        assert errors_for(
            phase_section("1", "Stand it up", "newcomp",
                          body="Creates: newcomp\n")) == []
        # the declarer has run and the component still is not there: the
        # claim was false, and the error names both phases
        done = errors_for(
            phase_section("1", "Stood it up", PROJECT, done=True,
                          body="Creates: newcomp\n"),
            phase_section("2", "Use it", "newcomp"))
        assert len(done) == 1
        assert done[0].startswith("phase P2:")
        assert "P1" in done[0] and "✅ DONE" in done[0]
        # nobody claims the name
        plain = errors_for(phase_section("1", "Use it", "newcomp"))
        assert len(plain) == 1
        assert "neither a `kc project list` component" in plain[0]
        # a LATER phase's declaration is no help — this phase runs first
        late = errors_for(
            phase_section("1", "Use it", "newcomp"),
            phase_section("2", "Stand it up", PROJECT,
                          body="Creates: newcomp\n"))
        assert len(late) == 1
        assert "neither a `kc project list` component" in late[0]


def test_the_run_stops_a_phase_a_false_claim_would_land_in_a_sibling():
    """P1 was to create `widget` here and a sibling has a `widget`
    (AIWF-332). The run does not stop on the plan, since P1's own component
    will shadow the sibling's. Where P1 merges without registering it, P2's
    name resolves in the sibling, and the run stops on the plan instead of
    dispatching P2 there."""
    phases = [("1", "Stand it up", PROJECT, False, "Creates: widget\n"),
              ("2", "Build it out", "widget")]
    for registers in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            sib = make_sibling(tmp, name="Deploy")
            slice_dir, repo = make_slice(tmp, phases=phases)
            mine = [PROJECT]

            def load(cwd, mine=mine):
                names = ["widget"] if Path(cwd).name == "Deploy" else mine
                return dict.fromkeys(names, Path(cwd))

            def build(loop, mine=mine, registers=registers):
                if registers:
                    mine.append("widget")

            script = [("code-writer", {"outcome": "done", "summary": "built"},
                       build)]
            script += [V["exec_done"], V["review_signoff"], *TAIL] \
                if registers else []
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            if not registers:   # the plan-doc nudge fixes nothing
                r._nudge = lambda *a, **kw: None
            with patched(kc_environment, load_project_dirs=load):
                code = run_to_exit(r)
            assert not r.script
            state = load_state(slice_dir)
            if registers:
                assert code == 0
                assert state["phases"]["2"]["landed"]["root"] == str(repo)
                continue
            assert code == 4
            assert "2" not in state["phases"]
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "plan_doc"
            assert "phase P2: Target `widget` is already a component of " \
                f"{sib}, and phase P1 declares" in bail["details"]
            assert f"P1 is stamped ✅ DONE and `kc project list` in {repo} " \
                "does not know that component" in bail["details"]


def test_the_plan_check_takes_a_declared_name_for_the_repo_creating_it():
    """A name a phase has still to create is that phase's, not a sibling's
    of the same name: the run's repos are the ones its phases will work in
    (AIWF-332)."""
    with tempfile.TemporaryDirectory() as tmp:
        deploy = make_sibling(tmp, name="Deploy")
        lib = make_sibling(tmp, name="Lib")
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)

        def check(*sections):
            (slice_dir / "plan.md").write_text(creating_plan(*sections))
            phases, structure = parse_plan(r.plan_path.read_text())
            assert structure == []
            roots, errors, not_cloned = r._plan_targets(phases)
            assert not_cloned == []
            return roots, errors, r._tool_roots()

        with patched(kc_environment, load_project_dirs=kc_lists(
                Deploy=["root", "widget"], Lib=["lib"])):
            r.project_dirs = {PROJECT: Path(repo)}
            # created here, by the phase itself and by one before it
            assert check(
                phase_section("1", "Generate", "root", body="Creates: root\n"),
                phase_section("2", "Build on it", "root")) == (
                    [str(repo)], [], [repo, repo])
            # created in a sibling: the name would be two siblings'
            roots, errors, tools = check(
                phase_section("1", "Stand it up", "../Lib",
                              body="Creates: widget\n"),
                phase_section("2", "Use it", "widget"))
            assert (roots, tools) == ([str(lib)], [lib])
            assert len(errors) == 1 and errors[0].startswith("phase P2:")
            assert str(deploy) in errors[0] and str(lib) in errors[0]
            # this repo's own, whatever a phase created in a sibling: the
            # driver appends a fix phase on a Target as the plan wrote it
            assert check(
                phase_section("1", "Stand it up", "../Lib", done=True,
                              body=f"Creates: root, {PROJECT}\n"),
                phase_section("2", "Fix it", PROJECT)) == (
                    [str(repo)], [], [repo])
            # created here, but only once the phase naming it has run
            roots, errors, _ = check(
                phase_section("1", "Use it", "widget"),
                phase_section("2", "Stand it up", PROJECT,
                              body="Creates: widget\n"))
            assert roots == [str(repo)]
            assert len(errors) == 1 and errors[0].startswith("phase P1:")


def test_a_phase_creates_the_component_the_next_phase_targets():
    """End to end: P1 declares it and registers it, P2 targets it, and the
    full test run sweeps it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Stand up the second project", PROJECT, False,
             "Creates: newcomp\n"),
            ("2", "Build it out", "newcomp"),
        ])
        components = {PROJECT: Path(repo)}

        def register(loop):
            components["newcomp"] = Path(repo)

        script = [
            ("code-writer", {"outcome": "done", "summary": "built"},
             register),
            V["exec_done"], V["review_signoff"], *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        with patched(kc_environment,
                     load_project_dirs=lambda cwd: dict(components)):
            assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        assert state["phases"]["2"]["target"] == "newcomp"
        swept = {component for _, component, _ in r.sweep_calls}
        assert swept == {PROJECT, "newcomp"}


# -- sibling-repo targets -----------------------------------------------------

def test_sibling_target_roots_git_and_gate_in_the_sibling():
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Chart change", "../Sibling"))
        assert run_to_exit(r) == 0
        # the phase's branch mutations landed in the sibling root (the doc
        # phase's branch lives in the invoking repo, by design)
        branch_ops = [(root, c) for root, c in r.fake_git.calls
                      if c[0] == "checkout"
                      and any("phase/074-P1" in a for a in c)]
        assert branch_ops and all(str(root) == str(sib)
                                  for root, c in branch_ops)
        # the executor is told where the work lands
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert "sibling repo" in prompt and "Sibling" in prompt


def test_sibling_without_manifest_has_no_deterministic_gate():
    with tempfile.TemporaryDirectory() as tmp:
        make_sibling(tmp, manifest=False)
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "X", "../Sibling"))
        assert run_to_exit(r) == 0
        assert r.gate_calls == [], "no gate run for a manifest-less sibling"


def test_a_sibling_phase_that_adds_its_manifest_is_gated_by_it():
    """The gate is read at gate time, in the phase's tree: the phase that
    bootstraps a sibling's `.kubecoder/project.yaml` runs `kc project test`
    there, though its Target resolved before the manifest existed — and its
    writer is told so up front (AIWF-77)."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp, manifest=False).resolve()
        slice_dir, repo = make_slice(tmp)
        writer = ("code-writer", {"outcome": "done", "summary": "built"},
                  adds_manifest(sib))
        r = ScriptedLoop(slice_dir, [writer, V["review_signoff"], *TAIL],
                         repo_root=repo)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Bootstrap", "../Sibling"))
        assert run_to_exit(r) == 0
        assert r.gate_calls == [("1", True)]
        assert r.gate_cwds == [sib]
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert (f"— but {sib} has no kc manifest, so the driver runs no gate "
                "there: test per that repo's own conventions; if this phase "
                "adds `.kubecoder/project.yaml`, the driver's gate is `kc "
                f"project test` and `kc project lint` from {sib}."
                ) in prompt.replace("\n", " ")


# -- a Target declared but not cloned (AIWF-73) --------------------------------
#
# A repo added to `.kubecoder/config.yaml` while the environment runs is
# cloned at the next pod start. Until then its sibling path is missing, and
# the loop took it for a wrong path: it nudged a session to fix a plan that
# was fine, then asked the operator.

def declaring(*dirs):
    """`declared_repo_dirs` answering as kc would with `dirs` in
    config.yaml, each at a GitHub url named after it."""
    return patched(kc_environment, declared_repo_dirs=lambda: {
        Path(d).resolve(): f"https://github.com/acme/{Path(d).name}"
        for d in dirs})


def kc_never_asked():
    raise AssertionError("kc must not be asked for this Target")


def test_a_pending_phase_on_a_declared_uncloned_repo_stops_the_run_unnudged():
    """No plan error and no nudge — not even beside a real plan error: the
    run bails `target_not_cloned`, an error (exit 3) naming the fix. A
    directory that is there but no checkout reads the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Rotate the secrets", "../SecretRotator"),
            ("2", "Chart it", "../Charts"),
            ("3", "A wrong name", "nosuch")])
        rotator, charts = Path(tmp) / "SecretRotator", Path(tmp) / "Charts"
        charts.mkdir()   # kc's mount point, nothing cloned into it
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r._last_session = lambda: ("sess-earlier", "code-writer")
        nudges = []
        r._nudge = lambda *a, **kw: nudges.append(a)
        with declaring(rotator, charts):
            try:
                r._load_plan()
            except Bailout as e:
                bail = e
            else:
                raise AssertionError("an uncloned Target must stop the run")
        assert bail.reason == "target_not_cloned" and bail.question is False
        assert not nudges
        lines = bail.details.splitlines()
        assert "the plan is fine" in lines[0]
        assert len(lines) == 3, "one line per uncloned phase, no plan error"
        assert lines[1] == (
            "- phase P1: Target `../SecretRotator` is declared but not "
            "cloned: `.kubecoder/config.yaml` lists "
            f"https://github.com/acme/SecretRotator at {rotator.resolve()}, "
            "and the environment has not checked it out (a repo added while "
            "the pod runs is cloned at its next start). Restart the "
            "environment (`kc env restart`) or clone it (`git clone "
            f"https://github.com/acme/SecretRotator {rotator.resolve()}`), "
            f"then run `kc project setup` in {rotator.resolve()}")
        assert lines[2].startswith("- phase P2: Target `../Charts` is "
                                   "declared but not cloned")


def test_a_run_whose_target_is_declared_and_uncloned_exits_3_before_any_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "Rotate the secrets", "../SecretRotator")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with declaring(Path(tmp) / "SecretRotator"):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "target_not_cloned"
        assert bail["question"] is False
        assert "declared but not cloned" in bail["details"]
        assert "kc project setup" in bail["details"]
        assert not r.spawned


def test_a_missing_target_kc_cannot_place_is_the_plan_question_it_was():
    """kc not answering, or config.yaml not declaring the path: the plain
    message, as before — the path may well be the plan's mistake."""
    def kc_down():
        raise ValueError("`kc env describe --output=json` failed (rc=1)")

    for answer in (kc_down, lambda: {Path("/work/Elsewhere"): "u"}):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "Rotate", "../SecretRotator")])
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            with patched(kc_environment, declared_repo_dirs=answer):
                assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "plan_doc" and bail["question"] is True
            assert ("Target `../SecretRotator` is not an existing directory"
                    in bail["details"])
            assert "declared but not cloned" not in bail["details"]


def test_a_done_phase_and_a_cloned_target_never_ask_kc():
    """A done phase's Target is not resolved at all, and a Target on disk
    resolves without kc — only a miss asks."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Rotated once", "../SecretRotator", True),
            ("2", "Chart change", "../Sibling")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, declared_repo_dirs=kc_never_asked):
            phases = r._load_plan()
            assert r._resolve_target("../Sibling").git_root == sib.resolve()
        assert [p.id for p in phases] == ["1", "2"]


def test_a_dry_run_names_a_declared_uncloned_target():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Rotate", "../SecretRotator"))
        loop = RunLoop(slice_dir, resume=False)
        with declaring(Path(tmp) / "SecretRotator"):
            code, out, err = dry_run_from(loop, root)
        assert code == 2
        assert "target=INVALID" in out
        assert ("phase P1: Target `../SecretRotator` is declared but not "
                "cloned") in err


# -- a sibling repo's component as a Target ------------------------------------
#
# Run from /work/Ansible, `kc project list` knows Ansible's components only, so
# `Target: aac-tools` — a component of ../ArgoCDTools — failed the plan check
# as neither a component nor a sibling path (AIWF-8). A bare name the invoking
# repo does not have is now looked up in the sibling repos' own lists.

def test_a_sibling_repos_component_resolves_in_that_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        sib = make_sibling(tmp, name="ArgoCDTools")
        make_sibling(tmp, name="Bare", manifest=False)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        lists = kc_lists(ArgoCDTools=["root", "aac-tools", "argocd-hook"])
        with patched(kc_environment, load_project_dirs=lists):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            target = r._resolve_target("aac-tools")
        assert target.kind == "project"
        assert target.git_root == sib and target.gate_cwd == sib
        assert target.gate_argv == ["kc", "project", "test",
                                    "--project", "aac-tools"]
        assert r._executor_where(target) == f" in the sibling repo {sib}"
        assert r._gate_hint(target, "base123") == (
            ": `kc project test --project aac-tools` and `kc project lint "
            f"--project aac-tools` from {sib}, and both for every other "
            "component the phase's diff touches. "
            f"{gate_commands.NOTHING_RAN_HINT}")
        # a checkout without a manifest has no components to ask for, and
        # the spec repo beside it has none either
        assert lists.asked == ["repo", "ArgoCDTools"]


def test_the_invoking_repos_components_shadow_a_siblings():
    """Every repo has a `root`; `Target: root` keeps meaning this one's — and
    a hit here never lists a sibling at all."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        make_sibling(tmp, name="ArgoCDTools")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        lists = kc_lists(repo=[PROJECT, "root"],
                         ArgoCDTools=["root", "aac-tools"])
        with patched(kc_environment, load_project_dirs=lists):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            target = r._resolve_target("root")
        assert target.git_root == repo and target.gate_cwd == repo
        assert r._executor_where(target) == ""
        assert r._gate_hint(target, "base123").startswith(
            ": `kc project test --project root`, and every other")
        assert lists.asked == ["repo"]


def test_the_invoking_repos_own_path_is_a_target_and_no_sibling():
    """What a `Creates:` clash has the author write (AIWF-332): the repo as
    a whole, gated by bare `kc project test`, in the tree the session is
    in."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (repo / ".git").mkdir()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        target = r._resolve_target("../repo")
        assert target.git_root == repo
        assert target.gate_argv == ["kc", "project", "test"]
        assert r._executor_where(target) == ""
        assert r._gate_hint(target, "base123").startswith(
            ": `kc project test` and `kc project lint` from")


def test_a_component_two_siblings_define_must_name_its_repo():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        make_sibling(tmp, name="ArgoCDTools")
        make_sibling(tmp, name="Charts")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, load_project_dirs=kc_lists(
                ArgoCDTools=["shared"], Charts=["shared"])):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            try:
                r._resolve_target("shared")
            except ValueError as e:
                assert "several sibling repos (ArgoCDTools, Charts)" in str(e)
                assert "`../ArgoCDTools`" in str(e)
            else:
                raise AssertionError("an ambiguous component must not resolve")


def test_a_sibling_kc_cannot_list_is_skipped_and_named():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        sib = make_sibling(tmp, name="ArgoCDTools")
        make_sibling(tmp, name="Broken")
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, load_project_dirs=kc_lists(
                ArgoCDTools=["aac-tools"], Broken="manifest does not parse")):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            assert r._resolve_target("aac-tools").git_root == sib
            try:
                r._resolve_target("nosuch")
            except ValueError as e:
                assert "neither a `kc project list` component" in str(e)
                assert ("siblings searched: ArgoCDTools; `kc project list` "
                        "failed in Broken") in str(e)
            else:
                raise AssertionError("an unknown name must not resolve")
        log = (slice_dir / "log.txt").read_text()
        assert "Broken skipped — manifest does not parse" in log


def test_a_phase_on_a_sibling_repos_component_lands_in_that_repo():
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp, name="ArgoCDTools")
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "Hook change", "argocd-hook")])
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        with patched(kc_environment, load_project_dirs=kc_lists(
                ArgoCDTools=["argocd-hook"])):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert state["phases"]["1"]["landed"]["root"] == str(sib)
        assert state["bases"][str(sib)] == "main"
        branch_ops = [root for root, c in r.fake_git.calls
                      if c[0] in ("checkout", "merge")
                      and any("phase/074-P1" in a for a in c)]
        assert branch_ops and all(root == sib for root in branch_ops)
        prompt = next(p for role, p in r.prompts if role == "code-writer")
        assert f"out in the sibling repo {sib}." in prompt
        assert f"--project argocd-hook` from {sib}" in prompt
        # the full test run covers the sibling's components too
        assert (str(sib), "argocd-hook", "test") in r.sweep_calls


def test_a_component_an_earlier_phase_creates_in_a_sibling_is_a_target():
    """P1 registers `aac-tools` in ../ArgoCDTools and says so; P2 targets it
    before it exists — the dry run and the plan check accept it through the
    declaration — and once P1 has merged the sibling lookup finds it."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp, name="ArgoCDTools")
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Stand up aac-tools", "../ArgoCDTools", False,
             "Creates: aac-tools\n"),
            ("2", "Build it out", "aac-tools"),
        ])
        argocd = ["root"]

        def load(cwd):
            names = argocd if Path(cwd).name == "ArgoCDTools" else [PROJECT]
            return dict.fromkeys(names, Path(cwd))

        def register(loop):
            argocd.append("aac-tools")

        with patched(kc_environment, load_project_dirs=load):
            dry = RunLoop(slice_dir, resume=False)
            dry.repo_root = repo
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                run_loop.cmd_dry_run(dry)
            assert "target=aac-tools [project]  (created by P1)" \
                in out.getvalue()
            script = [
                ("code-writer", {"outcome": "done", "summary": "built"},
                 register),
                V["exec_done"], V["review_signoff"],
                *TAIL,
            ]
            r = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        assert state["phases"]["2"]["landed"]["root"] == str(sib)
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert f"--project aac-tools` from {sib}" in writers[1]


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
