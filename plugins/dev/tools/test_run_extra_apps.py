"""Tests for run_extra_apps — the apps that a plan has run too, each held against the repos
that the run takes in and the apps that they have.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_extra_apps.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_target  # noqa: E402
import kc_environment  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_github import fake_clone  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, dry_run_from, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    GITHUB,
    kc_lists,
    make_sibling,
    make_slice,
    phase_section,
)

APPS = ("root", "pilot-ui", "core:backend", "core:frontend", "projects:backend")


def named(*rows):
    return "## Apps that run too\n\n" + "".join(f"- {r}\n" for r in rows) + "\n"


def a_loop(tmp, *rows, sections=None):
    """A loop over a plan that names `rows`, whose phases are `sections`: by
    default one on ../Sibling, so that none works in the repo it starts from."""
    slice_dir, repo = make_slice(tmp)
    make_sibling(tmp)
    (slice_dir / "plan.md").write_text("# plan\n\n" + named(*rows) + "\n".join(
        sections or [phase_section("1", "The chart", "../Sibling")]))
    return ScriptedLoop(slice_dir, [], repo_root=repo)


def read(loop, **lists):
    """What the plan names there, and the errors, `lists` the components of
    each repo."""
    with patched(kc_environment, load_project_dirs=kc_lists(
            **{"repo": APPS, "Sibling": ("root", "books:app"), **lists})):
        loop.project_dirs = kc_environment.load_project_dirs(loop.repo_root)
        loop._sibling_owners = None
        return loop._extra_apps(loop.plan_path.read_text())


def errors_of(*rows, sections=None, **lists):
    with tempfile.TemporaryDirectory() as tmp:
        loop = a_loop(tmp, *rows, sections=sections)
        return [e.replace(f"{tmp}/", "") for e in read(loop, **lists)[1]]


def test_an_app_goes_by_its_name_and_one_of_another_repo_with_that_repo():
    with tempfile.TemporaryDirectory() as tmp:
        loop = a_loop(tmp, "core — its pages use what pilot-ui drops",
                      "`root` — pilot-ui's own page — an em dash in it",
                      "../Sibling:books — it reads the API that core changes",
                      f"{Path(tmp) / 'Sibling'}:root — the chart's lint")
        extra, errors = read(loop)
        repo, sib = Path(tmp) / "repo", Path(tmp) / "Sibling"
        assert errors == []
        assert [(e.named, e.root, e.app, e.why) for e in extra] == [
            ("core", repo, "core", "its pages use what pilot-ui drops"),
            ("root", repo, "root", "pilot-ui's own page — an em dash in it"),
            ("../Sibling:books", sib, "books",
             "it reads the API that core changes"),
            (f"{sib}:root", sib, "root", "the chart's lint")]


def test_a_name_the_run_cannot_go_by_is_a_structure_error():
    for row, said in (
            ("cor", "repo has no app `cor`: its apps are root, core, projects"),
            # an app of another repo, by its name alone
            ("books", "repo has no app `books`"),
            ("../Sibling:core",
             "Sibling has no app `core`: its apps are root, books"),
            ("../Sibling", "it names a repository and no app of it "
                           "(`../Sibling:<app>`)"),
            ("core:backend", "`core:backend` is a component of repo, and an "
                             "app runs whole: name its app, `core`"),
            ("pilot-ui", "name its app, `root`"),
            ("../Sibling:books:app", "name its app, `../Sibling:books`"),
            # no phase targets it
            ("../Other:root", "the full test run does not take in Other."),
            ("github:acme:root", "is not a GitHub repo target")):
        [error] = errors_of(f"{row} — it would break")
        assert error.startswith(f"app that runs too `{row}`: "), error
        assert said in error, (row, error)
    # the full test run leaves the spec repo out, a phase's Target or not
    [error] = errors_of("../specs:root — why", sections=[
        phase_section("1", "A decision", "../specs")])
    assert "the full test run does not take in specs." in error
    assert errors_of("../Sibling:books — why", Sibling="kc says no") == [
        "app that runs too `../Sibling:books`: kc says no"]


def test_an_app_named_twice_is_an_error_under_two_names_of_its_repo_too():
    for again in ("core", "../repo:core"):
        with tempfile.TemporaryDirectory() as tmp:
            extra, errors = read(a_loop(tmp, "core — one", f"{again} — two",
                                        "../Sibling:root — three",
                                        "root — four"))
            assert errors == [f"app that runs too `{again}`: it is named twice"]
            assert [(e.named, e.why) for e in extra] == [
                ("core", "one"), ("../Sibling:root", "three"), ("root", "four")]


def test_an_app_that_a_phase_has_still_to_create_is_one_its_repo_has():
    def stands_up(done=False, target="root", name="agents:app"):
        return [phase_section("1", "Stand it up", target, done=done,
                              body=f"Creates: {name}\n"),
                phase_section("2", "Use it", "../Sibling")]

    row = "agents — its first page is tried on the shell"
    assert errors_of(row, sections=stands_up()) == []
    assert errors_of(row, sections=stands_up(target="agents:app")) == []
    # a phase stamped done whose component is not listed created none
    [error] = errors_of(row, sections=stands_up(done=True))
    assert "has no app `agents`: its apps are root, core, projects" in error
    # and one is created in its own repo alone
    sibling = stands_up(target="../Sibling")
    assert errors_of(f"../Sibling:{row}", sections=sibling) == []
    [error] = errors_of(row, sections=sibling)
    assert "repo has no app `agents`" in error


def test_an_app_of_a_repo_whose_manifest_a_phase_adds():
    for body, said in (("Creates: root, core:web\n", None),
                       ("", "New has no app `core`: it has no components")):
        with tempfile.TemporaryDirectory() as tmp:
            make_sibling(tmp, "New", manifest=False)
            loop = a_loop(tmp, "../New:core — why", sections=[
                phase_section("1", "Stand it up", "../New", body=body)])
            errors = read(loop, New="there is nothing to list")[1]
            assert [said in e for e in errors] == ([True] if said else [])


def test_a_github_repo_is_named_as_its_phase_names_it_and_never_cloned_for_a_row():
    row = f"{GITHUB}:core — why"
    with tempfile.TemporaryDirectory() as tmp:
        clone, calls, patch = fake_clone(tmp)
        with patch:
            [error] = read(a_loop(tmp, row), Widget=APPS)[1]
            assert "does not take in" in error and calls == []
    with tempfile.TemporaryDirectory() as tmp:
        clone, calls, patch = fake_clone(tmp)
        loop = a_loop(tmp, row, "github:other/Widget:core — why", sections=[
            phase_section("1", "The widget", GITHUB)])
        ensure = clone_of_acme(clone)
        with patch, patched(github_target, ensure_clone=ensure):
            extra, errors = read(loop, Widget=APPS)
        assert [(e.root, e.app) for e in extra] == [(clone.resolve(), "core")]
        assert errors == ["app that runs too `github:other/Widget:core`: "
                          "a checkout of acme/Widget"]


def clone_of_acme(clone):
    def ensure(target, *, owned=False):
        if target != GITHUB:
            raise ValueError("a checkout of acme/Widget")
        return clone
    return ensure


def test_a_repo_the_run_worked_in_is_taken_in_once_its_phases_are_done():
    done = [phase_section("1", "The chart", "../Sibling", done=True),
            phase_section("2", "The app", "root")]
    with tempfile.TemporaryDirectory() as tmp:
        loop = a_loop(tmp, "../Sibling:books — why", sections=done)
        assert "does not take in" in read(loop)[1][0]
        # as a dry run reads it, which has no state of its own
        loop.state_path.write_text(json.dumps(
            {"bases": {str(Path(tmp) / "Sibling"): "main"}}))
        assert read(loop)[1] == []


def test_a_plan_that_names_none_asks_kc_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [], repo_root=repo)
        lists = kc_lists()
        with patched(kc_environment, load_project_dirs=lists):
            assert loop._extra_apps(loop.plan_path.read_text()) == ([], [])
        assert lists.asked == []


def test_the_run_stops_on_a_name_it_cannot_read_and_goes_on_once_it_can():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plan = slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text.replace("## Phases", named("cor — a slip")
                                     + "## Phases"))
        assert run_to_exit(ScriptedLoop(slice_dir, [], repo_root=repo)) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "plan_doc" and bail["question"] is True
        assert "app that runs too `cor`: " in bail["details"]
        # read again at the resume; and a repo of one app runs whole anyway
        plan.write_text(text.replace("## Phases", named(
            "root — nothing is left out here") + "## Phases"))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert r.sweep_calls == [(str(repo), PROJECT, verb)
                                 for verb in ("lint", "build", "test")]


def test_the_dry_run_shows_what_the_plan_names():
    for rows, code in ((["core — why", "../Sibling:books — the API"], 0),
                       (["core — why", "nope — why"], 2)):
        with tempfile.TemporaryDirectory() as tmp:
            loop = a_loop(tmp, *rows)
            with patched(kc_environment, load_project_dirs=kc_lists(
                    repo=APPS, Sibling=("root", "books:app"))):
                rc, out, err = dry_run_from(loop, loop.repo_root)
            assert rc == code, err
            repo, sib = Path(tmp) / "repo", Path(tmp) / "Sibling"
            assert f"  app  core  root={repo}  runs too: why\n" in out
            assert (f"  app  ../Sibling:books  root={sib}  runs too: the API\n"
                    in out) is (code == 0)
            assert ("  - app that runs too `nope`: " in err) is (code == 2)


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
