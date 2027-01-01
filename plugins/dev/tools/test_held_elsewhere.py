"""Tests for held_elsewhere — a kc component whose files lie in another repo than the one that
lists it, as RecipeImportServer's `client` did (AIWF-337): refused as a Target, warned of by
preflight, and run by the driver with the commits of the repo that holds its files. Git is real; no
session, no suite and no kc runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_held_elsewhere.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_routes  # noqa: E402
import delivery  # noqa: E402
import delivery_gate  # noqa: E402
import delivery_rounds  # noqa: E402
import gate_commands  # noqa: E402
import held_elsewhere  # noqa: E402
import kc_environment  # noqa: E402
import preflight_kc  # noqa: E402
import red_run  # noqa: E402
import testkit_fixes_delivery  # noqa: E402
from loop_errors import Halted  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_delivery import T1, GatingLoop, door, quiet  # noqa: E402
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_fixes import FIXES_DONE, doing, fix_in  # noqa: E402
from testkit_fixes_delivery import APP, PassLoop, fix  # noqa: E402
from testkit_git import edit, local_commit, pushed, sh, with_origin  # noqa: E402
from testkit_loop import ScriptedLoop, halt_file  # noqa: E402
from testkit_slice import DOC_SELECTING_RC, component_argv, flat, make_slice  # noqa: E402

CLIENT_TEST = "kc project test --project client"


def lists(cwd):
    """`kc project list`: App has its own `app` and a `client` over Client's
    files; every other repo has its own `app`."""
    cwd = Path(cwd)
    if cwd.name in ("App", APP):
        return {"app": cwd, "client": cwd.parent / "Client"}
    return {"app": cwd}


def client_of(app, manifest=False):
    """Client beside `app`, with an origin and another clone of it to push
    from, and a manifest of its own only where the test says so."""
    root = app.parent / "Client"
    root.mkdir()
    (root / "a.txt").write_text("a\n")
    if manifest:
        (root / ".kubecoder").mkdir()
        (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
    sh(root, "init", "-q", "-b", "main")
    sh(root, "add", "-A")
    sh(root, "commit", "-qm", "init")
    return root, with_origin(app.parent, root)


class ClientLoop(GatingLoop):
    """GatingLoop that keeps each command of a full run too, in `swept`."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.swept = []

    def _run_sweep_cmd(self, root, component, verb, *args, **kw):
        self.swept.append((Path(root).name, component, verb))
        return super()._run_sweep_cmd(root, component, verb, *args, **kw)


@contextlib.contextmanager
def listed(manifest=False, client=True, **kw):
    """`door` whose App lists a component over Client's files, Client a repo of
    the run where `client`, and a full run made over the three as they stand."""
    kw.setdefault("ahead", ())
    with patched(kc_environment, load_project_dirs=lists), \
            door(loop=ClientLoop, **kw) as d:
        d.client, d.client_far = client_of(d.app, manifest)
        if client:
            d.r.state["bases"][str(d.client)] = "main"
        d.r.state["sweep_runs"] = 0
        d.r.state["gate_sweep"] = None
        full_run(d)
        d.r.ran.clear()
        yield d


def full_run(d, only=None):
    """A full run over the repos as they stand: the commands it ran."""
    targets = d.r._sweep_targets()
    d.r.swept.clear()
    quiet(lambda: d.r._run_gate_sweep(
        targets, d.r._sweep_heads(targets), only=only))
    return list(d.r.swept)


def all_of(repo, component):
    return [(repo, component, verb) for verb in gate_commands.SWEEP_VERBS]


def row_of(d, component="client", verb="test"):
    [row] = [row for row in d.r.state["gate_sweep"]["results"]
             if Path(row["repo"]) == d.app
             and (row["component"], row["verb"]) == (component, verb)]
    return row


# -- no Target -------------------------------------------------------------------

def refused(call):
    try:
        call()
    except ValueError as e:
        return flat(str(e))
    raise AssertionError("it is a Target")


def test_a_component_over_a_siblings_files_is_no_target():
    """A phase on it would have been branched, reviewed and pushed in the repo
    that lists it. What to write instead is said, by whether the sibling has a
    manifest."""
    for manifest, says in (
            (False, "Write a manifest in Client, `.kubecoder/project.yaml`"),
            (True, "Client has a manifest of its own, target it as")):
        with listed(manifest) as d:
            d.r.project_dirs = lists(d.app)
            said = refused(lambda d=d: d.r._resolve_target("client"))
            assert f"Target `client` is a component of {d.app}" in said
            assert f"whose `cwd`, {d.client}, lies outside that repo" in said
            assert says in said and "target it as `../Client`" in said
            assert "take `client` out of App's manifest" in said
            # nor is it a repo whose push the plan can hold
            assert "`client`" in refused(
                lambda d=d: d.r._resolve_target("client", held=True))
            # its own component, and the sibling by its path, are Targets
            assert d.r._resolve_target("app").git_root == d.app
            assert d.r._resolve_target("../Client").git_root == d.client


def test_a_siblings_component_over_other_files_is_no_target_either():
    """Listed by one sibling, over this repo's files or a third's. And of
    several that list it, the one to name is the one that holds them."""
    with listed(manifest=True) as d:
        d.r.repo_root, d.r.project_dirs = d.deploy, {"app": d.deploy}
        d.r._sibling_owners = None
        said = refused(lambda: d.r._resolve_target("client"))
        assert f"a component of {d.app}" in said and "`../Client`" in said
        both = {**lists(d.app)}
        with patched(kc_environment, load_project_dirs=lambda cwd: (
                {"client": Path(cwd)} if Path(cwd).name == "Client"
                else both if Path(cwd).name == "App" else {})):
            d.r._sibling_owners = None
            assert "path instead (`../Client`)" in refused(
                lambda: d.r._resolve_target("client"))


def test_a_directory_no_checkout_holds_has_no_repo_to_target():
    with tempfile.TemporaryDirectory() as tmp:
        root, bare = Path(tmp) / "App", Path(tmp) / "bare"
        root.mkdir()
        for cwd in (bare, root.parent / "gone"):
            bare.mkdir(exist_ok=True)
            said = held_elsewhere.refusal("client", root, cwd, root)
            assert f"No git checkout holds {cwd}" in said
            assert "`../" not in said


def test_the_dry_run_fails_on_such_a_target():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Client work", "client"), ("2", "Its own", "app")])
        loop = ScriptedLoop(slice_dir, [], repo_root=repo)
        out, err = io.StringIO(), io.StringIO()
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "client": Path(cwd).parent / "Client"}), \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                assert e.code == 2
            else:
                raise AssertionError("the plan is drivable")
        said = flat(out.getvalue() + err.getvalue())
        assert "phase P1: Target `client` is a component of" in said
        assert "phase P2" not in said


def test_a_phase_that_registered_it_is_not_what_is_wrong():
    """The refusal is the message, not that the name never appeared."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Lists it", "app", True, "Creates: client\n"),
            ("2", "Client work", "client")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "client": Path(cwd).parent / "Client"}):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            phases, _ = parse_plan(r.plan_path.read_text())
            _, [error], _ = r._plan_targets(phases)
        assert error.startswith("phase P2: Target `client` is a component of")


def test_a_ruling_names_such_a_component_still():
    """The full run has rows of it, and the operator rules on a red one."""
    with listed(plan="## Driver rulings\n\n- accept client test — flaky") as d:
        d.r.project_dirs = lists(d.app)
        [(ruling, target)] = d.r._current_rulings()
        assert (target.name, target.git_root) == ("client", d.app)
        row = {**row_of(d), "outcome": "red", "green": False}
        assert d.r._ruled_rows([row])[0][0] == "accepted"
        assert d.r._row_ruled(row) == "client"


# -- the full test run -------------------------------------------------------------

def test_its_green_goes_with_the_repo_that_holds_its_files():
    """RecipeImportServer's sweep r2 took the client's green though the client
    had moved a whole phase. And it stands where the server alone moved."""
    with listed() as d:
        assert full_run(d) == [], "nothing moved"
        assert row_of(d)["reused"] == "sweep r1"
        local_commit(d.client, "src/screen.ts")
        assert full_run(d) == all_of("App", "client")
        local_commit(d.app, "src/server.py")
        assert full_run(d) == all_of("App", "app")
        # an uncommitted edit there is a tree of its own, as anywhere
        (d.client / "a.txt").write_text("edited\n")
        assert full_run(d) == all_of("App", "client")
        # and the command is the manifest's that lists it
        (d.app / ".kubecoder" / "project.yaml").write_text("projects:\n")
        assert ("App", "client", "test") in full_run(d)


def test_only_a_test_stands_across_markdown_there():
    with listed() as d:
        local_commit(d.client, "README.md")
        assert full_run(d) == [("App", "client", "lint"),
                               ("App", "client", "build")]


def test_a_suite_that_changed_the_tree_it_ran_on_leaves_no_green():
    with listed() as d:
        local_commit(d.client, "src/screen.ts")
        real = d.r._run_sweep_cmd

        def writes(root, component, verb, *args, **kw):
            if component == "client":
                (d.client / f"left-{verb}.txt").write_text("by the suite\n")
            return real(root, component, verb, *args, **kw)
        d.r._run_sweep_cmd = writes
        full_run(d)
        d.r._run_sweep_cmd = real
        assert full_run(d) == all_of("App", "client")


def test_its_greens_are_kept_over_a_halt_while_that_repo_stands():
    """Pilot's halt stops a full run between two of its commands. The run goes
    on with the rest of them, and in the repo that holds its files a commit
    made meanwhile has every one of them run again, and none of App's own."""
    for moved in (False, True):
        with listed() as d, halt_file(d.slice_dir.parent) as halt:
            d.r.state["gate_greens"] = []
            real = d.r._run_sweep_cmd

            def halts(root, component, verb, *args, real=real, halt=halt,
                      **kw):
                if (component, verb) == ("client", "build"):
                    halt.touch()
                return real(root, component, verb, *args, **kw)
            d.r._run_sweep_cmd = halts
            with contextlib.suppress(Halted):
                full_run(d)
            assert d.r.swept == [*all_of("App", "app"),
                                 *all_of("App", "client")[:2]]
            green = d.r.state["gate_greens"][-1]
            assert (green["component"], green["verb"], green["tree"]) == (
                "client", "build", d.r._tree_now(d.client))
            d.r._run_sweep_cmd = real
            halt.unlink()
            if moved:
                local_commit(d.client, "src/screen.ts")
            assert full_run(d) == [
                *all_of("App", "client")[0 if moved else 2:],
                *all_of("Deploy", "app")]
            assert d.r.state["gate_sweep"]["run"] == 2 + moved


def test_the_record_has_the_commit_its_suites_ran_on():
    with listed() as d:
        sweep = d.r.state["gate_sweep"]
        assert row_of(d)["held"] == str(d.client)
        assert "held" not in row_of(d, "app")
        assert sweep["commits"][str(d.client)] == d.head(d.client)
        # what a dispatch reads of it: no heading for a repo with no row
        said = d.r._sweep_block(sweep, "{every_row}")
        head = d.head(d.client)[:12]
        assert f"client test → GREEN, its files in Client @ {head}" in said
        assert "- Client @" not in said
        local_commit(d.client, "src/screen.ts")
        assert "Client" in d.r._sweep_block(sweep, "{every_row}")
        assert d.r._moved_since_sweep(
            d.r._sweep_heads(d.r._sweep_targets())) == [str(d.client)]


def test_a_run_for_origins_commits_in_the_sibling_takes_the_component():
    """Alone, whether the sibling has a manifest or not: App's other rows, and
    the commit they ran on, stand."""
    for manifest in (False, True):
        with listed(manifest) as d:
            local_commit(d.app, "src/server.py")
            before = dict(d.r.state["gate_sweep"]["commits"])
            local_commit(d.client, "src/screen.ts")
            pushed(d.client_far, "theirs.txt", "x\n")
            d.r.swept.clear()
            assert quiet(d.r._take_test_origin)
            assert quiet(d.r._full_run_for_push)
            assert d.r.swept == all_of("App", "client") + (
                all_of("Client", "app") if manifest else [])
            sweep = d.r.state["gate_sweep"]
            assert sweep["commits"] == {**before,
                                        str(d.client): d.head(d.client)}
            assert len(sweep["results"]) == 9 + 3 * manifest
            assert set(sweep["since"]) == {str(d.app), str(d.deploy)}
            assert "origin_since" not in sweep
            # and nothing more is owed
            assert quiet(d.r._full_run_for_push) and len(d.r.swept) <= 6


def test_origins_commits_a_hand_brought_into_the_sibling_have_it_run_again():
    with listed() as d:
        pushed(d.client_far, "theirs.txt", "x\n")
        sh(d.client, "pull", "-q", "origin", "main")
        local_commit(d.client, "src/screen.ts")
        d.r.swept.clear()
        assert d.deliver() is False and d.out(d.client)
        assert d.r.swept == all_of("App", "client")


def red_client(d, **facts):
    """The full run again, red on the client's suite."""
    local_commit(d.client, "src/screen.ts")
    d.r.sweep_reds.add(("client", "test"))
    real = d.r._run_sweep_cmd

    def red(root, component, verb, *args, **kw):
        row = real(root, component, verb, *args, **kw)
        if row["outcome"] == "red":
            row.update(facts)
        return row
    d.r._run_sweep_cmd = red
    full_run(d)
    return d.r.state["gate_sweep"]


def test_a_red_of_it_is_a_phase_on_the_repo_that_holds_its_files():
    """No test-fixer works on it, and no worktree of App is asked about it."""
    with listed(ahead=("App",)) as d:
        red_client(d, rerun={"outcome": "red", "log": "/logs/again.log",
                             "duration_s": 1, "reds": None})
        assert quiet(d.r._full_test_run) is True
        assert not d.r.spawned and not d.r.ran
        [(pid, rec)] = d.r.state["red_phases"].items()
        assert rec["target"] == "../Client"
        plan = (d.slice_dir / "plan.md").read_text()
        assert f"### P{pid} — Resolve the full test run's red in ../Client" \
            in plan
        assert f"`{CLIENT_TEST}`, run in {d.app}, is red" in plan
        # the plan that holds it loads, and its fix has the suite run again
        d.r.project_dirs = lists(d.app)
        assert [p.target for p in d.r._load_plan() if not p.done] == [
            "../Client"]
        d.merges(pid, d.client)
        d.r.sweep_reds.clear()
        d.r.swept.clear()
        assert quiet(d.r._full_test_run) is False
        assert d.r.swept == all_of("App", "client")


def test_its_failing_tests_are_not_run_on_the_commit_before_the_slice():
    """App's worktree of that commit has no Client beside it, and what a run
    there came to would place them all the same."""
    with listed(ahead=("App",)) as d:
        listing = d.slice_dir / "listed.txt"
        listing.write_text(f"{T1}\n")
        for component, ran in (("client", False), ("app", True)):
            rerun = {"outcome": "red", "list": str(listing),
                     "tests": [{"test": T1, "tree": "red"}]}
            quiet(lambda d=d, c=component, rerun=rerun: d.r._place_sweep_red(
                component_argv(c), d.app, c, d.slice_dir, rerun))
            assert bool(d.r.ran) is ran, component


def test_a_red_of_it_that_a_hand_fixed_there_is_run_again():
    """Client has no manifest, so no row and no commit of it was looked at."""
    with listed() as d:
        red_client(d)
        assert not d.r._full_run_owed()
        local_commit(d.client, "src/fixed.ts")
        assert d.r._full_run_owed()
        d.r.sweep_reds.clear()
        d.r.swept.clear()
        quiet(d.r._ensure_gate_sweep)
        assert ("App", "client", "test") in d.r.swept


def test_a_noted_red_of_it_stands_on_that_repos_commit():
    with listed() as d:
        sweep = red_client(d, rerun={"outcome": "green", "duration_s": 1,
                                     "log": "/logs/again.log", "reds": []})
        quiet(lambda: red_run.note(d.r, sweep, row_of(d)))
        [noted] = d.r.state["noted_reds"]
        assert noted["head"] == d.head(d.client)
        assert d.r._sweep_reds(sweep) == []
        local_commit(d.app, "src/server.py")
        full_run(d)
        assert d.r._sweep_reds(d.r.state["gate_sweep"]) == []
        local_commit(d.client, "src/more.ts")
        full_run(d)
        assert len(d.r._sweep_reds(d.r.state["gate_sweep"])) == 1


# -- Delivery's gate and the fixes pass ----------------------------------------------

def test_deliverys_gate_runs_it_on_what_was_written_there_since():
    """A phase, the docs or the wrap-up in Client, which has no gate."""
    with listed() as d:
        local_commit(d.client, "src/screen.ts")
        assert d.deliver() is False and d.out(d.client)
        assert d.r.ran == all_of("App", "client")


def test_a_change_of_the_manifest_alone_runs_it_only_as_the_root_apps():
    """Its command is that manifest's, whose changes are the root app's."""
    for name, runs in (("client", True), ("web:client", False)):
        def listing(cwd, name=name):
            return {name if c == "client" else c: at
                    for c, at in lists(cwd).items()}

        with listed() as d, patched(kc_environment, load_project_dirs=listing):
            d.r._elsewhere.clear()   # what `listed`'s own names gave
            full_run(d)
            d.r.ran.clear()
            edit(d.app, ".kubecoder/project.yaml", "projects:\n")
            assert d.deliver() is False and d.out(d.app)
            assert (("App", name, "test") in d.r.ran) is runs, name
            assert ("App", "app", "test") in d.r.ran
            # a full test run takes no green across it
            edit(d.app, ".kubecoder/project.yaml", "projects: \n")
            assert ("App", name, "test") in full_run(d)


def test_its_tests_run_whole_where_the_gate_selects():
    """App's paths say nothing of Client's: a selection by them is of none."""
    with listed() as d:
        edit(d.app, ".aiworkflowrc", DOC_SELECTING_RC)
        local_commit(d.client, "src/screen.ts")
        quiet(lambda: delivery_gate._gate_run(
            d.r, delivery_rounds._open_round(d.r), d.app))
        assert ("App", "client", "test") in d.r.ran
        assert CLIENT_TEST not in d.r.state["delivery"]["gates"][str(d.app)][
            "gate_selection"]
        assert "client test (whole: its files lie in another repo)" in (
            d.slice_dir / "log.txt").read_text()


def test_a_round_of_the_sibling_alone_has_its_component_gated():
    with listed() as d:
        for root in (d.app, d.client):
            local_commit(root, "src/work.ts")
        rnd = delivery_rounds._open_round(d.r)
        rnd["only"] = [str(d.client)]
        assert quiet(lambda: delivery_gate._gate(d.r, rnd, delivery.RUN)) is None
        assert d.r.ran == all_of("App", "client")
        rnd["only"] = [str(d.deploy)]
        assert delivery_gate._gated(d.r, rnd) == [(d.deploy, None)]


def test_a_red_of_it_at_the_gate_is_a_phase_there_and_no_fixers():
    with listed(suites={"client": [[T1]]}) as d:
        local_commit(d.client, "src/screen.ts")
        assert d.deliver() is True and not d.r.spawned
        [rec] = d.r.state["red_phases"].values()
        assert rec["target"] == "../Client"


@contextlib.contextmanager
def fixing(in_client=True, reds=0, **kw):
    """The fixes pass of a slice that had Client among its repos, its one fix
    in Client or in App, whose suite over Client's files is red `reds` times."""
    class Loop(PassLoop):
        _doc_gate_exec = GatingLoop._doc_gate_exec
        ran = []

        def _run_doc_gate(self, ds, *args, root=None, **kw):
            green, log = GatingLoop._run_doc_gate(self, ds, *args,
                                                  root=root, **kw)
            # the gate of App's `client` is the one Client has
            over = [root, *(self._held_elsewhere(root).values())]
            self.gated |= {(str(repo), sh(repo, "rev-parse", "HEAD"))
                           for repo in over if green}
            return green, log

        def _gate_exec(self, argv, cwd, log_file, env=None):
            Loop.ran.append((Path(cwd).name, argv[4], argv[2]))
            log_file.write("ran\n")
            red = (argv[4], argv[2]) == ("client", "test") and self.reds
            self.reds -= 1 if red else 0
            return 1 if red else 0

    Loop.reds = reds
    with patched(kc_environment, load_project_dirs=lists), \
            patched(testkit_fixes_delivery, PassLoop=Loop), \
            testkit_fixes_delivery.fixing(**kw) as p:
        root, _ = client_of(p.repos[APP])
        name = "Client" if in_client else APP
        p.repos["Client"], p.fixes = root, {"B1": name}
        p.start["Client"] = p.head("Client")
        state = p.state
        state["bases"][str(root)] = "main"
        state["phases"]["9"] = {
            "status": "merged", "target": "../Client", "landed": {
                "root": str(root), "base": p.head("Client"),
                "head": p.head("Client")}}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        p.ran = Loop.ran
        yield p


def fix_there(p):
    name = p.fixes["B1"]
    return [(FIXES_DONE, doing(fix_in(p.repos[name], "B1", "a.txt")))]


def test_a_fix_in_the_sibling_is_gated_by_the_component_over_it():
    with fixing() as p:
        assert p.delivers(wrap_ups=fix_there(p)) == {"B1": "landed"}
        assert [ran for ran in p.ran if ran[0] == APP] \
            == all_of(APP, "client")
        assert p.out("Client") == [fix("B1")]


def test_a_fix_its_suite_is_red_with_is_left_out():
    with fixing(reds=9) as p:
        assert p.delivers(wrap_ups=fix_there(p)) == {"B1": "carded"}
        assert "whose files are in Client, is red with them on two runs" \
            in p.card("B1")
        assert p.out("Client") == [] and not p.r.spawned


def test_a_red_of_it_leaves_no_fix_of_another_repo_out():
    with fixing(in_client=False, reds=9) as p:
        assert p.delivers(wrap_ups=fix_there(p)) == {"B1": "landed"}
        [entry] = [e for e in p.entered() if e["kind"] == "defect"]
        assert entry["headline"].startswith(f"{APP}/client's test is red")
        assert "its files are in Client, which they did not change" \
            in flat(" ".join(entry["body"]))
        assert close_out_routes.route(entry)[0] == "card:author"


# -- preflight ----------------------------------------------------------------------

def test_preflight_warns_of_it_and_passes():
    with tempfile.TemporaryDirectory() as tmp:
        root, client = Path(tmp) / "App", Path(tmp) / "Client"
        for repo in (root, client):
            (repo / ".git").mkdir(parents=True)
        (root / "sub").mkdir()
        rows = [{"name": "app", "cwd": str(root / "sub"), "description": ""},
                {"name": "client", "cwd": str(client), "description": ""}]
        out = io.StringIO()
        with patched(preflight_kc, list_components=lambda *_: rows), \
                contextlib.redirect_stdout(out):
            preflight_kc.check_manifest(root)
        [line] = out.getvalue().splitlines()
        assert line.startswith("warning: the component `client` of")
        assert "No phase can target it" in line
        assert "Write a manifest in Client" in line and "`../Client`" in line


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
