"""Tests for preflight_kc, the checks that ask `kc`.

A broken control plane is an *environment* fault (exit 2), and its report is relayed from whichever
stream spoke. A shared repo whose manifest declares a setup is one warning line. The run baseline
runs `kc project setup` before its build, from the repo root under the run loop's setup timeout;
setup never decides: a red or timed-out one is a warning line under a green build and part of a red
build's message. A manifest with an app called `github` is refused. check_kc and the rest of the
manifest's own check are not covered here, but for the warning on a component whose files another
repo holds, which test_held_elsewhere.py has.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_kc.py` or via pytest.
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

import kc_environment  # noqa: E402
import preflight_kc  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    DAEMON_DOWN,
    fake_subprocess,
    refused,
    run_json,
    scripted_subprocess,
    stubbed,
)

HEALTHY = ("worker daemon:  ok (reachable)\n"
           "controller:     ok (reachable, authenticated)\n"
           "environment:    MyApp-1 (running)\n")


# -- check_kc_status ---------------------------------------------------------

def test_a_healthy_control_plane_passes_silently():
    subproc = fake_subprocess(0, HEALTHY)
    with patched(preflight_kc, subprocess=subproc):
        preflight_kc.check_kc_status()
    assert subproc.calls == [["kc", "status"]]


def test_a_broken_control_plane_is_an_environment_failure():
    """Exit 2, not 1: the project is not the one asked to fix it."""
    subproc = fake_subprocess(1, DAEMON_DOWN)
    stderr = io.StringIO()
    with patched(preflight_kc, subprocess=subproc):
        with contextlib.redirect_stderr(stderr):
            try:
                preflight_kc.check_kc_status()
                raise AssertionError("expected SystemExit")
            except SystemExit as exit_:
                assert exit_.code == 2
    assert "connection refused" in stderr.getvalue(), (
        "the report must be relayed — it says which half is down")


def test_a_precondition_failure_speaks_through_stderr():
    """`kc status` prints its health report to stdout but a broken/outdated pod
    (unset env token) to stderr; preflight relays whichever spoke."""
    subproc = fake_subprocess(
        1, "", "kc status is not configured for this pod: "
               "KUBECODER_ENV_TOKEN unset (broken or outdated pod)")
    stderr = io.StringIO()
    with patched(preflight_kc, subprocess=subproc):
        with contextlib.redirect_stderr(stderr):
            try:
                preflight_kc.check_kc_status()
                raise AssertionError("expected SystemExit")
            except SystemExit:
                pass
    assert "KUBECODER_ENV_TOKEN unset" in stderr.getvalue()


# -- check_manifest ----------------------------------------------------------

def manifest_of(*names):
    """What `kc project list --output=json` answers for these components."""
    return json.dumps([{"name": name, "cwd": "/work/App", "description": ""}
                       for name in names])


def test_an_app_called_github_is_refused_with_its_components_and_why():
    with patched(preflight_kc, subprocess=fake_subprocess(
            0, manifest_of("root", "github:backend", "core:backend",
                           "github:frontend"))):
        code, message = refused(preflight_kc.check_manifest, Path("/work/App"))
    assert code == 1
    assert ("has an app called `github`, by `github:backend` and "
            "`github:frontend`") in message
    assert "a plan names a repo on GitHub as `github:<owner>/<name>`" in message
    assert "Give the app another name" in message
    # it is the app's name alone that is taken
    with patched(preflight_kc, subprocess=fake_subprocess(
            0, manifest_of("root", "github", "core:github", "githubs:app"))):
        preflight_kc.check_manifest(Path("/work/App"))


def test_a_slice_is_refused_on_it_when_it_is_planned_and_when_it_is_run():
    subproc = scripted_subprocess(
        [(("project", "list"), (0, manifest_of("github:app"), ""))])
    for profile in ("plan", "run"):
        with stubbed(check_kc_status=lambda: None,
                     repo_root=lambda: Path("/work/App")):
            code, report, _ = run_json(profile, subproc)
        assert (code, report["check"]) == (1, "manifest"), profile
        assert "`github:app`" in report["fact"], profile


# -- check_baseline_build ----------------------------------------------------

SETUP = ["kc", "project", "setup"]
BUILD = ["kc", "project", "build"]


class kc_verbs:
    """Stands in for the `subprocess` module under the baseline: answers each
    `kc project <verb>` from `answers` by verb — `(rc, stdout, stderr)`, or an
    exception to raise — `(0, "", "")` by default, and records every call's
    argv in `.calls` and its keyword arguments in `.kwargs`."""

    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []
        self.kwargs = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        self.kwargs.append(kwargs)
        answer = self.answers.get(argv[2], (0, "", ""))
        if isinstance(answer, BaseException):
            raise answer
        return subprocess.CompletedProcess(argv, *answer)


def setup_timed_out(output=None):
    return subprocess.TimeoutExpired(
        SETUP, kc_environment.SETUP_TIMEOUT, output=output)


def baseline(subproc):
    """check_baseline_build in /work/MyApp over `subproc`. Returns
    (exit_code, stdout, stderr) — exit_code None when it passed."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with patched(preflight_kc, subprocess=subproc), \
            contextlib.redirect_stdout(stdout), \
            contextlib.redirect_stderr(stderr):
        try:
            preflight_kc.check_baseline_build(Path("/work/MyApp"))
        except SystemExit as exit_:
            return exit_.code, stdout.getvalue(), stderr.getvalue()
    return None, stdout.getvalue(), stderr.getvalue()


def numbered(name, count):
    return "".join(f"{name} line {n}\n" for n in range(1, count + 1))


def test_a_green_baseline_build_passes_silently():
    subproc = kc_verbs(setup=(0, "root: ok\n", ""), build=(0, "root: ok\n", ""))
    assert baseline(subproc) == (None, "", "")
    assert subproc.calls == [SETUP, BUILD]


def test_setup_runs_from_the_repo_root_before_the_build_under_its_timeout():
    """The run loop's own bound on a hung setup; the build keeps none."""
    subproc = kc_verbs()
    baseline(subproc)
    assert subproc.calls == [SETUP, BUILD]
    setup, build = subproc.kwargs
    assert setup["cwd"] == build["cwd"] == "/work/MyApp"
    assert setup["timeout"] == kc_environment.SETUP_TIMEOUT
    assert setup["capture_output"] and setup["text"]
    assert "timeout" not in build


def test_a_manifest_with_no_build_statement_passes():
    """kc exits 3 (KC-81) when no component has a build statement — nothing
    ran, so there is no baseline to break (Ansible slice 026)."""
    subproc = kc_verbs(build=(
        3, "root: no build statements — skipped\n"
           "ansible: no build statements — skipped\n", ""))
    assert baseline(subproc) == (None, "", "")


def test_a_repo_with_no_setup_and_a_green_build_passes_silently():
    """Exit 3 from setup is a repo that defines none — not red."""
    subproc = kc_verbs(setup=(3, "root: no setup statements — skipped\n", ""))
    assert baseline(subproc) == (None, "", "")
    assert subproc.calls == [SETUP, BUILD]


def test_a_red_setup_under_a_green_build_passes_with_one_warning_line():
    """Setup does not decide, the build does — as in the run loop's
    `_setup_targets`; what setup could not install is the phase gates'."""
    subproc = kc_verbs(setup=(1, "npm ERR! code E404\nnpm ERR! 404 pg\n\n", ""))
    code, stdout, stderr = baseline(subproc)
    assert code is None and stderr == ""
    assert stdout.count("\n") == 1, "one line"
    assert stdout.startswith("warning: ")
    assert "`kc project setup` failed (exit 1)" in stdout
    assert "`kc project build` was green, so the run goes on" in stdout
    assert stdout.rstrip("\n").endswith("(setup's last line: npm ERR! 404 pg)")


def test_a_timed_out_setup_under_a_green_build_passes_with_a_warning():
    """A hung setup is killed at SETUP_TIMEOUT; its partial output arrives
    as bytes, or not at all."""
    timeout = kc_environment.SETUP_TIMEOUT
    for output, last in ((b"resolving deps\nfetching pg\n",
                          " (setup's last line: fetching pg)"),
                         (None, "")):
        subproc = kc_verbs(setup=setup_timed_out(output))
        code, stdout, stderr = baseline(subproc)
        assert code is None and stderr == "", output
        assert subproc.calls == [SETUP, BUILD]
        assert stdout.count("\n") == 1, output
        assert stdout.startswith(
            f"warning: `kc project setup` timed out after {timeout}s, ")
        assert "`kc project build` was green" in stdout
        assert stdout.rstrip("\n").endswith(
            "could not install" + last), stdout


def test_a_red_baseline_build_is_the_projects_to_fix():
    code, stdout, message = baseline(kc_verbs(build=(1, "ansible: FAILED\n", "")))
    assert code == 1 and stdout == ""
    assert message.startswith(
        "Baseline `kc project build` failed — the suite must be green before "
        "a slice runs")
    assert "ansible: FAILED" in message


def test_a_green_setup_under_a_red_build_carries_setups_last_lines():
    """A green setup tells the reader the red is not install state."""
    subproc = kc_verbs(setup=(0, numbered("setup", 30), ""),
                       build=(1, numbered("build", 50), ""))
    code, _, message = baseline(subproc)
    assert code == 1
    prose = message.splitlines()[0]
    assert "ran green before it, so the red is not install state" in prose
    assert "fix setup's own failure first" not in message
    assert "`kc project setup` → GREEN (exit 0):" in message
    assert "setup line 30" in message and "setup line 11" in message
    assert "setup line 10\n" not in message
    assert "`kc project build` → RED (exit 1):" in message
    assert "build line 50" in message and "build line 11" in message
    assert "build line 10\n" not in message
    assert message.index("setup line 30") < message.index("build line 11")


def test_a_red_setup_under_a_red_build_names_setup_as_the_first_fix():
    subproc = kc_verbs(setup=(1, numbered("setup", 30), "npm ERR! 404 pg\n"),
                       build=(1, "TS2307: Cannot find module 'pg'\n", ""))
    code, stdout, message = baseline(subproc)
    assert code == 1 and stdout == ""
    fact, fix = message.splitlines()[:2]
    assert fact.startswith("Baseline `kc project build` failed")
    assert fact.endswith("`kc project setup`, run before it, failed (exit 1).")
    assert fix.startswith("Fix setup's own failure first")
    assert fix.endswith("Then fix the baseline, or narrow the manifest's build list.")
    assert "`kc project setup` → RED (exit 1):" in message
    assert "npm ERR! 404 pg" in message and "setup line 12" in message
    assert "setup line 11\n" not in message
    assert "TS2307: Cannot find module 'pg'" in message
    assert (message.index("npm ERR! 404 pg")
            < message.index("`kc project build` → RED")
            < message.index("TS2307"))


def test_a_timed_out_setup_under_a_red_build_says_so():
    timeout = kc_environment.SETUP_TIMEOUT
    subproc = kc_verbs(setup=setup_timed_out("fetching pg\n"),
                       build=(1, "TS2307: Cannot find module 'pg'\n", ""))
    code, _, message = baseline(subproc)
    assert code == 1
    fact, fix = message.splitlines()[:2]
    assert fact.endswith(
        f"`kc project setup`, run before it, timed out after {timeout}s.")
    assert fix.startswith("Fix setup's own failure first")
    assert f"`kc project setup` → timed out after {timeout}s:" in message
    assert "fetching pg" in message and "TS2307" in message


# -- check_shared_setup ------------------------------------------------------

INFO = ["kc", "project", "info"]


def shared_setup(shared, subproc):
    """check_shared_setup over `shared` — the dirs kc marks shared, or the
    ValueError kc not answering raises — and `subproc`. Returns stdout."""
    def dirs():
        if isinstance(shared, BaseException):
            raise shared
        return shared
    stdout = io.StringIO()
    with patched(kc_environment, shared_repo_dirs=dirs), \
            patched(preflight_kc, subprocess=subproc), \
            contextlib.redirect_stdout(stdout):
        preflight_kc.check_shared_setup()
    return stdout.getvalue()


def test_a_shared_repo_whose_manifest_declares_a_setup_is_warned_on():
    """A phase worktree gets no `kc project setup`: a shared repo whose
    manifest declares one is one `warning:` line, never a failure. A shared
    repo without a manifest — every spec repo — is not asked, and one whose
    manifest declares no setup is silent."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        specs, tooled, plain = root / "Specs", root / "Tooled", root / "Plain"
        for repo in (tooled, plain):
            (repo / ".kubecoder").mkdir(parents=True)
            (repo / ".kubecoder" / "project.yaml").write_text("components: []\n")
        specs.mkdir()

        class info_by_repo(kc_verbs):
            def run(self, argv, **kwargs):
                out = ("Tooled project build and test automation:\n\n"
                       "- setup:  app\n- test:  app\n"
                       if kwargs["cwd"] == str(tooled)
                       else "Plain project build and test automation:\n\n"
                            "- test:  app\n")
                self.answers = {"info": (0, out, "")}
                return super().run(argv, **kwargs)

        subproc = info_by_repo()
        out = shared_setup({specs, tooled, plain}, subproc)
        assert subproc.calls == [INFO, INFO], "the spec repo is not asked"
        assert out.count("\n") == 1 and out.startswith(
            f"warning: {tooled} is a repo kc marks shared, and its manifest "
            "declares a setup")
        assert "runs no `kc project setup`" in out
        # kc not answering passes, and says nothing
        assert shared_setup(ValueError("kc env describe failed"),
                            kc_verbs()) == ""


# -- one live call -----------------------------------------------------------

def test_against_the_real_kc_status():
    """Pins the invocation to the actual CLI rather than only to the stub: in a
    healthy pod the check passes silently. Skipped where `kc` is absent, or
    where the environment really is unhealthy (that is the check working)."""
    if shutil.which("kc") is None:
        return
    if subprocess.run(["kc", "status"], capture_output=True).returncode != 0:
        return
    preflight_kc.check_kc_status()


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
